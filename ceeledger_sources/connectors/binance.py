"""Binance (global, api.binance.com) read-only connector.

Official docs this connector was built from (all read on 2026-12-07, see the research ledger):
  * Spot REST general / signing : https://developers.binance.com/en/docs/products/spot/rest-api
  * Spot account endpoints      : https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/account
  * Wallet capital endpoints    : https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/capital
  * Wallet API-key permissions  : https://developers.binance.com/en/docs/catalog/core-trading-wallet/api/rest-api/account
  * C2C (P2P) trade history     : https://developers.binance.com/en/docs/catalog/investment-and-services-c2-c/api/rest-api/~
  * Fiat orders                 : https://developers.binance.com/en/docs/catalog/investment-and-services-fiat/api/rest-api/~
  * Convert trade history       : https://developers.binance.com/en/docs/catalog/core-trading-convert/api/rest-api/trade

Authentication (HMAC keys): every SIGNED request is a GET with the key in the ``X-MBX-APIKEY`` header and a
query string ``<params>&recvWindow=<ms>&timestamp=<ms>&signature=<hex>`` where
``signature = HMAC_SHA256(secret, <query string before &signature>)`` as lower-case hex. The payload is
percent-encoded BEFORE signing (Binance enforces this with -1022 from 2026-01-15).

Read-only by construction: ``_request`` only ever issues GET and only to the whitelisted paths below.
No order, cancel, transfer or withdrawal endpoint is implemented. Secrets are never logged or put in errors.

Nothing here has been run against a live Binance account (no keys available); status ``fixture_tested``.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterator, Optional
from urllib.parse import quote, urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, SourceError
from ..core.http import HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import epoch_ms, from_ms, hmac_hex, to_ms

# Every path this connector may ever call. All are documented GET endpoints.
P_TIME = "/api/v3/time"
P_EXCHANGE_INFO = "/api/v3/exchangeInfo"
P_ACCOUNT = "/api/v3/account"
P_MY_TRADES = "/api/v3/myTrades"
P_API_RESTRICTIONS = "/sapi/v1/account/apiRestrictions"
P_C2C = "/sapi/v1/c2c/orderMatch/listUserOrderHistory"
P_DEPOSITS = "/sapi/v1/capital/deposit/hisrec"
P_WITHDRAWALS = "/sapi/v1/capital/withdraw/history"
P_FIAT_ORDERS = "/sapi/v1/fiat/orders"
P_CONVERT = "/sapi/v1/convert/tradeFlow"
_ALLOWED_PATHS = frozenset({
    P_TIME, P_EXCHANGE_INFO, P_ACCOUNT, P_MY_TRADES, P_API_RESTRICTIONS, P_C2C,
    P_DEPOSITS, P_WITHDRAWALS, P_FIAT_ORDERS, P_CONVERT,
})

# Kinds whose events also tell us which assets the user has touched (used to find spot symbols).
_HINT_KINDS = (Kind.CONVERT, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER, Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL)

_P2P_STATUS = {
    "COMPLETED": "completed",
    "CANCELLED": "cancelled", "CANCELLED_BY_SYSTEM": "cancelled",
}  # PENDING / TRADING / BUYER_PAYED / DISTRIBUTING / IN_APPEAL -> "pending"
_FIAT_STATUS = {
    "Successful": "completed", "Finished": "completed",
    "Failed": "failed", "Refund Failed": "failed", "Order Partial Credit Stopped": "failed",
    "Refunded": "cancelled", "Expired": "cancelled",
}  # Processing / Refunding -> "pending"
_DEPOSIT_STATUS = {1: "completed", 6: "completed", 2: "failed", 7: "failed"}  # 0 / 8 -> pending
_WITHDRAW_STATUS = {6: "completed", 3: "failed", 5: "failed", 1: "cancelled"}  # 0 / 2 / 4 -> pending


def _d(v: Any) -> Optional[Decimal]:
    """Decimal from the exchange's string/int value. Never via float."""
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _s(v: Any) -> Optional[str]:
    return None if v is None or v == "" else str(v)


class BinanceConnector(Connector):
    info = SourceInfo(
        slug="binance",
        name="Binance",
        docs_url="https://developers.binance.com/en/docs/products/spot/rest-api",
        auth_fields=(
            AuthField("api_key", "API key", secret=False, help="From Binance > Profile > API Management."),
            AuthField("api_secret", "Secret key", secret=True, help="Shown once when the key is created."),
            AuthField(
                "symbols", "Spot symbols (optional)", secret=False, required=False,
                help="Comma-separated spot pairs to scan for trades, e.g. BTCUSDT,ETHUSDT. Leave empty to auto-detect "
                     "from balances and wallet/convert/P2P activity.",
            ),
        ),
        required_permissions=("Enable Reading",),
        supports=frozenset({
            Kind.TRADE, Kind.P2P_ORDER, Kind.DEPOSIT, Kind.WITHDRAWAL,
            Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL, Kind.CONVERT,
        }),
        p2p="native",
        ip_whitelist="optional",
        history_limits=(
            "Spot trades: per-symbol; symbols are auto-detected from current balances and wallet/convert/P2P activity "
            "in the sync window, so a pair whose base asset you no longer hold and never moved in the window can be "
            "missed (list it in 'Spot symbols'). Deposits/withdrawals: queried in 89-day windows. P2P/C2C: queried "
            "in 30-day windows; the retention depth of this endpoint was not stated on the docs page read (other "
            "sources suggest roughly 6 months), so import older P2P orders from Binance's own export. Fiat orders and "
            "Convert: 30-day windows (conservative); fiat covers Binance-supported fiat rails only, not NGN P2P. "
            "Not covered: Earn/staking rewards, dust conversion, margin, futures, card purchases (/fiat/payments)."
        ),
        region_notes=(
            "api.binance.com refuses requests from some regions (for example the US, where Binance.US is a separate "
            "service not covered here) and from many cloud/VPN IPs (HTTP 451 or 403). Run the sync from a permitted "
            "location. An API key created for Binance.com does not work on Binance.US."
        ),
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.binance.com"

    # tunables (class attributes so tests can shrink them)
    RECV_WINDOW = 5000                 # ms; docs recommend <= 5000, max 60000
    TRADES_PAGE_LIMIT = 1000           # myTrades max
    MAX_AUTO_SYMBOLS = 300             # weight 20 each; guard against runaway scans
    C2C_WINDOW_DAYS = 30
    DEPOSIT_WINDOW_DAYS = 89           # docs: default window 90 days; stay just inside it
    WITHDRAW_WINDOW_DAYS = 89
    FIAT_WINDOW_DAYS = 30
    CONVERT_WINDOW_DAYS = 30
    CONVERT_MIN_WINDOW_SECONDS = 3600
    FIAT_GAP_SECONDS = 1.0             # fiat/orders is a heavy UID-weight endpoint (45000)
    WEIGHT_SOFT_CAP = 5400             # of the documented example 6000/min IP weight

    def __init__(self, *args: Any, sleep: Callable[[float], None] = time.sleep, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._sleep = sleep
        self._offset_ms = 0            # server_time - local_time, learned only after a -1021
        self._memo: dict[tuple, list[LedgerEvent]] = {}
        self._symbol_meta: Optional[dict[str, tuple[str, str]]] = None
        self._failed: set[tuple] = set()
        self.warnings: list[str] = []
        self._last_fiat_call = 0.0

    # ------------------------------------------------------------------------------------------
    # signing + transport (GET only)
    # ------------------------------------------------------------------------------------------
    @staticmethod
    def encode_params(items: list[tuple[str, Any]]) -> str:
        """Percent-encode (RFC 3986, space -> %20) in the given order. This exact string is signed AND sent."""
        return urlencode([(k, str(v)) for k, v in items], quote_via=quote, safe="")

    def build_signed_query(self, params: dict[str, Any], timestamp_ms: int, recv_window: Optional[int] = None) -> str:
        items = list(params.items())
        items.append(("recvWindow", self.RECV_WINDOW if recv_window is None else recv_window))
        items.append(("timestamp", timestamp_ms))
        payload = self.encode_params(items)
        return f"{payload}&signature={hmac_hex(self.credentials['api_secret'], payload)}"

    def _now_ms(self) -> int:
        return epoch_ms(self.clock()) + self._offset_ms

    def _get(self, path: str, params: Optional[dict[str, Any]] = None, *, signed: bool = True) -> Any:
        """The ONLY network entry point. Always GET, only whitelisted paths."""
        if path not in _ALLOWED_PATHS:
            raise SourceError(f"refusing to call non-whitelisted path {path}")
        params = dict(params or {})
        for attempt in (0, 1):
            if signed:
                self.require_credentials()
                query = self.build_signed_query(params, self._now_ms())
                headers = {"X-MBX-APIKEY": self.credentials["api_key"]}
            else:
                query = self.encode_params(list(params.items()))
                headers = {}
            resp = self.http.send(HttpRequest("GET", self.base_url + path, query, headers))
            self._respect_weight(resp.headers)
            try:
                data = json.loads(resp.text, parse_float=str) if resp.text else None
            except ValueError:
                data = None
            try:
                self._raise_for_status(resp.status, resp.headers, data, resp.text)
            except _ClockSkew:
                if attempt == 1 or not signed:
                    raise AuthError("Binance rejected the timestamp (-1021). Fix this computer's clock.") from None
                self._sync_offset()
                continue
            return data
        raise AssertionError("unreachable")  # pragma: no cover

    def _sync_offset(self) -> None:
        data = self._get(P_TIME, signed=False)
        self._offset_ms = int(data["serverTime"]) - epoch_ms(self.clock())

    def _respect_weight(self, headers: Any) -> None:
        for k, v in headers.items():
            if k.lower() == "x-mbx-used-weight-1m":
                try:
                    if int(v) >= self.WEIGHT_SOFT_CAP:
                        self._sleep(60)
                except ValueError:
                    pass

    def _raise_for_status(self, status: int, headers: Any, data: Any, text: str) -> None:
        code = msg = None
        if isinstance(data, dict) and isinstance(data.get("code"), int) and "msg" in data:
            code, msg = data["code"], str(data["msg"])
        if status == 418:
            retry = next((float(v) for k, v in headers.items() if k.lower() == "retry-after" and _isnum(v)), None)
            raise RateLimitError("Binance has temporarily banned this IP (HTTP 418). Stop and retry later.", retry)
        if status == 451:
            raise SourceError("Binance refused this IP/region (HTTP 451 restricted location). "
                              "Run from a permitted location; see the setup guide.")
        if code is not None and (status >= 400 or code < 0):
            if code == -1021:
                raise _ClockSkew()
            if code in (-2014, -2015, -1022):
                raise AuthError(f"Binance rejected the key (code {code}): {msg}")
            if code in (-1003, -1015):
                raise RateLimitError(f"Binance rate limit (code {code}): {msg}")
            raise ApiError(status, code, msg or "")
        if status >= 400:
            raise ApiError(status, None, text[:200])
        # C2C / fiat envelope: code is a string, "000000" means success
        if isinstance(data, dict) and data.get("success") is False:
            raise ApiError(status, data.get("code"), str(data.get("message", ""))[:200])

    # ------------------------------------------------------------------------------------------
    # ping / verify
    # ------------------------------------------------------------------------------------------
    def ping(self) -> dict:
        t0 = self.clock()
        data = self._get(P_TIME, signed=False)
        server = int(data["serverTime"])
        return {"ok": True, "serverTime": server, "clock_skew_ms": server - epoch_ms(t0)}

    def verify(self) -> VerifyResult:
        try:
            self.require_credentials()
        except SourceError as e:
            return VerifyResult(ok=False, message=str(e))
        try:
            return self._verify_api_restrictions()
        except AuthError as e:
            return VerifyResult(ok=False, message=f"Binance rejected the key: {e}")
        except RateLimitError as e:
            return VerifyResult(ok=False, message=str(e))
        except SourceError as e:
            # apiRestrictions unavailable for this key type: fall back to the spot account flags
            try:
                return self._verify_account_flags(str(e))
            except SourceError as e2:
                return VerifyResult(ok=False, message=str(e2))

    _RISKY_FLAGS = (
        ("enableWithdrawals", "withdrawals"),
        ("enableSpotAndMarginTrading", "spot_margin_trading"),
        ("enableMargin", "margin"),
        ("enableFutures", "futures"),
        ("enableInternalTransfer", "internal_transfer"),
        ("permitsUniversalTransfer", "universal_transfer"),
        ("enableVanillaOptions", "vanilla_options"),
        ("enablePortfolioMarginTrading", "portfolio_margin_trading"),
        ("enableFixApiTrade", "fix_api_trade"),
    )

    def _verify_api_restrictions(self) -> VerifyResult:
        d = self._get(P_API_RESTRICTIONS)
        if not isinstance(d, dict):
            raise ApiError(200, None, "unexpected apiRestrictions response")
        found = [name for flag, name in (("enableReading", "reading"), ("enableFixReadOnly", "fix_read_only")) if d.get(flag)]
        risky = [name for flag, name in self._RISKY_FLAGS if d.get(flag)]
        found += risky
        warnings: list[str] = []
        if not d.get("enableReading"):
            warnings.append("Key does not have 'Enable Reading'; CeeLedger cannot import anything.")
        if risky:
            warnings.append("Key can do more than read (" + ", ".join(risky) + "). Create a new read-only key and delete this one.")
        if not d.get("ipRestrict"):
            warnings.append("Key has no IP restriction. Binance only allows read access for unrestricted keys, but "
                            "restricting to your server IP is still recommended.")
        created = d.get("createTime")
        label = f"Binance API key created {from_ms(created):%Y-%m-%d}" if created else "Binance API key"
        ok = bool(d.get("enableReading"))
        msg = "Key accepted; read-only." if ok and not risky else (
            "Key accepted but has risky permissions." if ok else "Key accepted but reading is disabled.")
        return VerifyResult(ok=ok, account_label=label, permissions_found=found, risky_permissions=risky,
                            warnings=warnings, message=msg)

    def _verify_account_flags(self, why: str) -> VerifyResult:
        d = self._get(P_ACCOUNT, {"omitZeroBalances": "true"})
        found, risky = ["reading"], []
        if d.get("canTrade"):
            risky.append("spot_trading")
        if d.get("canWithdraw"):
            risky.append("withdrawals")
        found += risky
        warnings = ["Used /api/v3/account fallback (apiRestrictions unavailable: " + why[:120] + ")."]
        if risky:
            warnings.append("Account flags show trade/withdraw capability. Make sure the API key itself is read-only.")
        label = f"Binance uid {d['uid']}" if d.get("uid") else "Binance account"
        return VerifyResult(ok=True, account_label=label, permissions_found=found, risky_permissions=risky,
                            warnings=warnings, message="Key accepted (fallback check).")

    # ------------------------------------------------------------------------------------------
    # sync / fetch
    # ------------------------------------------------------------------------------------------
    def sync(self, since: datetime, until: datetime, kinds=None):  # type: ignore[override]
        wanted = list(kinds) if kinds else sorted(self.info.supports, key=lambda k: k.value)
        wanted.sort(key=lambda k: k is Kind.TRADE)      # trades last: they reuse asset hints from the others
        res = super().sync(since, until, wanted)
        if self.warnings and "trade" in res.coverage:
            res.coverage["trade"]["note"] += " | " + " | ".join(self.warnings)
        return res

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        handler = {
            Kind.TRADE: self._fetch_trades,
            Kind.P2P_ORDER: self._fetch_p2p,
            Kind.DEPOSIT: self._fetch_deposits,
            Kind.WITHDRAWAL: self._fetch_withdrawals,
            Kind.FIAT_DEPOSIT: lambda s, u: self._fetch_fiat(s, u, 0),
            Kind.FIAT_WITHDRAWAL: lambda s, u: self._fetch_fiat(s, u, 1),
            Kind.CONVERT: self._fetch_convert,
        }.get(kind)
        if handler is None:
            from ..core.errors import UnsupportedError
            raise UnsupportedError(f"binance does not provide {kind.value}")
        if kind in _HINT_KINDS:                       # memoise: also feeds spot symbol discovery
            key = (kind, since, until)
            if key not in self._memo:
                try:
                    self._memo[key] = list(handler(since, until))
                except SourceError:
                    self._failed.add(key)
                    raise
            yield from self._memo[key]
        else:
            yield from handler(since, until)

    @staticmethod
    def _in_range(ts: datetime, since: datetime, until: datetime) -> bool:
        return since <= ts < until

    @staticmethod
    def _win_params(start: datetime, end: datetime, start_key: str, end_key: str) -> dict[str, int]:
        return {start_key: to_ms(start), end_key: to_ms(end) - 1}   # endTime is inclusive on Binance

    # ---- spot trades -------------------------------------------------------------------------
    def _exchange_symbols(self) -> dict[str, tuple[str, str]]:
        if self._symbol_meta is None:
            d = self._get(P_EXCHANGE_INFO, signed=False)
            self._symbol_meta = {
                s["symbol"]: (s["baseAsset"], s["quoteAsset"]) for s in (d or {}).get("symbols", [])
            }
        return self._symbol_meta

    def _asset_hints(self, since: datetime, until: datetime) -> set[str]:
        hints: set[str] = set()
        try:
            acct = self._get(P_ACCOUNT, {"omitZeroBalances": "true"})
            for b in acct.get("balances", []):
                if (_d(b.get("free")) or 0) + (_d(b.get("locked")) or 0) > 0:
                    hints.add(b["asset"].upper())
        except SourceError as e:
            self.warnings.append(f"could not read balances for symbol discovery: {str(e)[:100]}")
        for kind in _HINT_KINDS:
            if (kind, since, until) in self._failed:
                continue
            try:
                for ev in self.fetch(kind, since, until):
                    for a in (ev.base_asset, ev.quote_asset):
                        if a:
                            hints.add(a.upper())
            except SourceError as e:
                self.warnings.append(f"symbol discovery skipped {kind.value}: {str(e)[:100]}")
        return hints

    def _fetch_trades(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        meta = self._exchange_symbols()
        explicit = [s.strip().upper() for s in (self.credentials.get("symbols") or "").split(",") if s.strip()]
        if explicit:
            symbols = explicit
        else:
            hints = self._asset_hints(since, until)
            symbols = sorted(s for s, (base, _q) in meta.items() if base in hints)
            if len(symbols) > self.MAX_AUTO_SYMBOLS:
                self.warnings.append(
                    f"{len(symbols)} candidate symbols; scanned the first {self.MAX_AUTO_SYMBOLS}. "
                    "Set 'Spot symbols' to cover the rest.")
                symbols = symbols[: self.MAX_AUTO_SYMBOLS]
        for sym in symbols:
            if sym not in meta:
                self.warnings.append(f"symbol {sym} not in exchangeInfo (delisted?); skipped")
                continue
            yield from self._trades_for_symbol(sym, meta[sym], since, until)

    def _trades_for_symbol(self, symbol: str, bq: tuple[str, str], since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # fromId paging (oldest first) avoids the startTime/endTime window rules entirely; filter client-side.
        from_id = 0
        while True:
            rows = self._get(P_MY_TRADES, {"symbol": symbol, "fromId": from_id, "limit": self.TRADES_PAGE_LIMIT})
            if not isinstance(rows, list):
                raise ApiError(200, None, "unexpected myTrades response")
            done = False
            for r in rows:
                ts = from_ms(r["time"])
                if ts >= until:
                    done = True
                    break
                if ts >= since:
                    yield self._trade_event(symbol, bq, r, ts)
            if done or len(rows) < self.TRADES_PAGE_LIMIT:
                return
            from_id = int(rows[-1]["id"]) + 1

    @staticmethod
    def _trade_event(symbol: str, bq: tuple[str, str], r: dict, ts: datetime) -> LedgerEvent:
        return LedgerEvent(
            source="binance", kind=Kind.TRADE, external_id=f"{symbol}:{r['id']}", ts=ts, account_id="spot",
            side=Side.BUY if r.get("isBuyer") else Side.SELL,
            base_asset=bq[0], base_qty=_d(r["qty"]), quote_asset=bq[1], quote_qty=_d(r["quoteQty"]),
            price=_d(r["price"]), fee_asset=_s(r.get("commissionAsset")), fee_qty=_d(r.get("commission")),
            status="completed", payment_reference=_s(r.get("orderId")), raw=r,
        )

    # ---- P2P / C2C ---------------------------------------------------------------------------
    def _fetch_p2p(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        rows_per_page = 100
        for w0, w1 in iter_windows(since, until, self.C2C_WINDOW_DAYS):
            batch: list[LedgerEvent] = []
            for trade_type in ("BUY", "SELL"):
                page = 1
                while True:
                    d = self._get(P_C2C, {"tradeType": trade_type, "startTimestamp": to_ms(w0),
                                          "endTimestamp": to_ms(w1) - 1, "page": page, "rows": rows_per_page})
                    data = (d or {}).get("data") or []
                    for r in data:
                        ev = self._p2p_event(r, trade_type)
                        if self._in_range(ev.ts, since, until):
                            batch.append(ev)
                    total = int((d or {}).get("total") or 0)
                    if len(data) < rows_per_page or page * rows_per_page >= total:
                        break
                    page += 1
            yield from sorted(batch, key=lambda e: e.ts)

    @staticmethod
    def _p2p_event(r: dict, requested_type: str) -> LedgerEvent:
        direction = str(r.get("tradeType") or requested_type).upper()
        fee = _d(r.get("commission")) or Decimal(0)
        if fee == 0:
            fee = _d(r.get("takerCommission")) or Decimal(0)
        return LedgerEvent(
            source="binance", kind=Kind.P2P_ORDER, external_id=str(r["orderNumber"]), ts=from_ms(r["createTime"]),
            side=Side.BUY if direction == "BUY" else Side.SELL,
            base_asset=str(r["asset"]).upper(), base_qty=_d(r["amount"]),
            quote_asset=str(r["fiat"]).upper(), quote_qty=_d(r["totalPrice"]), price=_d(r["unitPrice"]),
            fee_asset=str(r["asset"]).upper(), fee_qty=fee,
            status=_P2P_STATUS.get(str(r.get("orderStatus")), "pending"),
            counterparty=_s(r.get("counterPartNickName")), payment_method=_s(r.get("payMethodName")),
            payment_reference=str(r["orderNumber"]), raw=r,
        )

    # ---- crypto deposits / withdrawals -------------------------------------------------------
    def _paged_offset(self, path: str, base: dict[str, Any]) -> Iterator[dict]:
        offset, limit = 0, 1000
        while True:
            rows = self._get(path, {**base, "offset": offset, "limit": limit})
            if not isinstance(rows, list):
                raise ApiError(200, None, f"unexpected response from {path}")
            yield from rows
            if len(rows) < limit:
                return
            offset += limit

    def _fetch_deposits(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for w0, w1 in iter_windows(since, until, self.DEPOSIT_WINDOW_DAYS):
            evs = []
            for r in self._paged_offset(P_DEPOSITS, self._win_params(w0, w1, "startTime", "endTime")):
                ts = from_ms(r["insertTime"])
                if not self._in_range(ts, since, until):
                    continue
                evs.append(LedgerEvent(
                    source="binance", kind=Kind.DEPOSIT, external_id=str(r.get("id") or r["txId"]), ts=ts,
                    base_asset=str(r["coin"]).upper(), base_qty=_d(r["amount"]),
                    status=_DEPOSIT_STATUS.get(int(r.get("status", 0)), "pending"),
                    tx_hash=_s(r.get("txId")), address=_s(r.get("address")), network=_s(r.get("network")), raw=r))
            yield from sorted(evs, key=lambda e: e.ts)

    def _fetch_withdrawals(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for w0, w1 in iter_windows(since, until, self.WITHDRAW_WINDOW_DAYS):
            evs = []
            for r in self._paged_offset(P_WITHDRAWALS, self._win_params(w0, w1, "startTime", "endTime")):
                ts = datetime.strptime(r["applyTime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)  # docs: UTC
                if not self._in_range(ts, since, until):
                    continue
                coin = str(r["coin"]).upper()
                evs.append(LedgerEvent(
                    source="binance", kind=Kind.WITHDRAWAL, external_id=str(r.get("id") or r["txId"]), ts=ts,
                    base_asset=coin, base_qty=_d(r["amount"]), fee_asset=coin, fee_qty=_d(r.get("transactionFee")),
                    status=_WITHDRAW_STATUS.get(int(r.get("status", 0)), "pending"),
                    tx_hash=_s(r.get("txId")), address=_s(r.get("address")), network=_s(r.get("network")),
                    payment_reference=_s(r.get("withdrawOrderId")), raw=r))
            yield from sorted(evs, key=lambda e: e.ts)

    # ---- fiat orders -------------------------------------------------------------------------
    def _fetch_fiat(self, since: datetime, until: datetime, transaction_type: int) -> Iterator[LedgerEvent]:
        kind = Kind.FIAT_DEPOSIT if transaction_type == 0 else Kind.FIAT_WITHDRAWAL
        rows_per_page = 500
        for w0, w1 in iter_windows(since, until, self.FIAT_WINDOW_DAYS):
            evs = []
            page = 1
            while True:
                gap = self.FIAT_GAP_SECONDS - (time.monotonic() - self._last_fiat_call)
                if gap > 0 and self._last_fiat_call:
                    self._sleep(gap)
                d = self._get(P_FIAT_ORDERS, {"transactionType": transaction_type, "beginTime": to_ms(w0),
                                              "endTime": to_ms(w1) - 1, "page": page, "rows": rows_per_page})
                self._last_fiat_call = time.monotonic()
                data = (d or {}).get("data") or []
                for r in data:
                    ts = from_ms(r["createTime"])
                    if not self._in_range(ts, since, until):
                        continue
                    cur = str(r["fiatCurrency"]).upper()
                    evs.append(LedgerEvent(
                        source="binance", kind=kind, external_id=str(r["orderNo"]), ts=ts,
                        base_asset=cur, base_qty=_d(r["amount"]), fee_asset=cur, fee_qty=_d(r.get("totalFee")),
                        status=_FIAT_STATUS.get(str(r.get("status")), "pending"),
                        payment_method=_s(r.get("method")), payment_reference=str(r["orderNo"]), raw=r))
                total = int((d or {}).get("total") or 0)
                if len(data) < rows_per_page or page * rows_per_page >= total:
                    break
                page += 1
            yield from sorted(evs, key=lambda e: e.ts)

    # ---- convert -----------------------------------------------------------------------------
    def _fetch_convert(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for w0, w1 in iter_windows(since, until, self.CONVERT_WINDOW_DAYS):
            evs = [e for e in self._convert_window(w0, w1) if self._in_range(e.ts, since, until)]
            yield from sorted(evs, key=lambda e: e.ts)

    def _convert_window(self, w0: datetime, w1: datetime) -> list[LedgerEvent]:
        d = self._get(P_CONVERT, {"startTime": to_ms(w0), "endTime": to_ms(w1) - 1, "limit": 1000})
        rows = (d or {}).get("list") or []
        if (d or {}).get("moreData") and (w1 - w0).total_seconds() > self.CONVERT_MIN_WINDOW_SECONDS:
            mid = w0 + (w1 - w0) / 2
            mid = mid.replace(microsecond=(mid.microsecond // 1000) * 1000)
            return self._convert_window(w0, mid) + self._convert_window(mid, w1)   # order-agnostic split
        if (d or {}).get("moreData"):
            self.warnings.append(f"convert window {w0:%Y-%m-%d %H:%M} still truncated at minimum size")
        return [self._convert_event(r) for r in rows]

    @staticmethod
    def _convert_event(r: dict) -> LedgerEvent:
        st = str(r.get("orderStatus", "")).upper()
        status = "completed" if st == "SUCCESS" else ("failed" if st in ("FAIL", "FAILED") else "pending")
        # ratio = to per 1 from; inverseRatio = from per 1 to  => price of 1 unit of the acquired asset in given asset
        return LedgerEvent(
            source="binance", kind=Kind.CONVERT, external_id=str(r.get("orderId") or r["quoteId"]),
            ts=from_ms(r["createTime"]), account_id="spot", side=Side.BUY,
            base_asset=str(r["toAsset"]).upper(), base_qty=_d(r["toAmount"]),
            quote_asset=str(r["fromAsset"]).upper(), quote_qty=_d(r["fromAmount"]),
            price=_d(r.get("inverseRatio")), status=status, raw=r)


class _ClockSkew(Exception):
    """Internal: -1021 INVALID_TIMESTAMP, triggers one retry with the server-time offset."""


def _isnum(v: Any) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


CONNECTOR = BinanceConnector
