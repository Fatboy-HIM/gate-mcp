"""Bybit (v5 REST) read-only connector.

Docs used (all read on 2026-12-07):
  * Auth/signing   https://bybit-exchange.github.io/docs/v5/guide
  * Key info       https://bybit-exchange.github.io/docs/v5/user/apikey-info      GET  /v5/user/query-api
  * Executions     https://bybit-exchange.github.io/docs/v5/order/execution       GET  /v5/execution/list
  * Deposits       https://bybit-exchange.github.io/docs/v5/asset/deposit/deposit-record
  * Withdrawals    https://bybit-exchange.github.io/docs/v5/asset/withdraw/withdraw-record
  * P2P orders     https://bybit-exchange.github.io/docs/p2p/order/order-list     POST /v5/p2p/order/simplifyList
  * Server time    https://bybit-exchange.github.io/docs/v5/market/time

READ-ONLY GUARANTEE: every request goes through ``_call``. It only allows ``GET`` and a single
named read-only ``POST`` (the P2P order *list*, which Bybit documents as POST). No order, cancel,
transfer or withdrawal endpoint exists in this module.
"""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterator, Mapping, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ..core.http import HttpClient, HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import epoch_ms, from_ms, hmac_hex, to_ms

RECV_WINDOW = "5000"

# The ONLY non-GET call this module is allowed to make (documented read-only list endpoint).
_READ_ONLY_POSTS = frozenset({"/v5/p2p/order/simplifyList"})

# Permission strings from GET /v5/user/query-api that let a key move or risk funds. Only
# meaningful when the key is NOT readOnly (see verify()).
_RISKY_PERMISSIONS = {
    "ContractTrade": {"Order", "Position"},
    "Spot": {"SpotTrade"},
    "Wallet": {"AccountTransfer", "SubMemberTransfer", "SubMemberTransferList", "Withdraw"},
    "Options": {"OptionsTrade"},
    "Derivatives": {"DerivativesTrade"},
    "Exchange": {"ExchangeHistory"},
    "Earn": {"Earn"},
    "FiatP2P": {"FiatP2POrder", "Advertising"},
    "FiatBitPay": {"FaitPayOrder"},
    "FiatConvertBroker": {"FiatConvertBrokerOrder"},
    "BitCard": {"BitCard"},
    "BlockTrade": None,       # None => any entry is risky
    "Compliance": None,
}

# retCode -> how we classify it (docs: https://bybit-exchange.github.io/docs/v5/error)
_AUTH_CODES = {10003, 10004, 10007, 10010, 10002, 10009, 33004}
_PERM_CODES = {10005}
_RATE_CODES = {10006, 10018}

# Quote suffixes used to split a spot symbol such as BTCUSDT (Bybit returns no base/quote fields
# on /v5/execution/list). Longest suffix wins.
_QUOTES = ("USDT", "USDC", "USDE", "USD1", "EUR", "BRL", "PLN", "TRY", "GBP", "AUD", "BTC", "ETH", "SOL", "DAI", "BRZ", "JPY", "IDR", "NGN")


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _ms(v: Any) -> Optional[datetime]:
    if v in (None, "", "0", 0):
        return None
    try:
        return from_ms(int(Decimal(str(v))))
    except (ValueError, InvalidOperation):
        return None


def _split_symbol(symbol: str) -> tuple[str, Optional[str]]:
    for q in sorted(_QUOTES, key=len, reverse=True):
        if symbol.endswith(q) and len(symbol) > len(q):
            return symbol[: -len(q)], q
    return symbol, None


class BybitConnector(Connector):
    info = SourceInfo(
        slug="bybit",
        name="Bybit",
        docs_url="https://bybit-exchange.github.io/docs/v5/guide",
        auth_fields=(
            AuthField("api_key", "API key", secret=False, help="From Bybit > Account > API > Create New Key."),
            AuthField("api_secret", "API secret", secret=True, help="Shown once when the key is created."),
        ),
        required_permissions=(
            "Key type: Read-Only (NOT Read-Write)",
            "Spot / Unified Trading read access for trade history",
            "Wallet / Assets read access for deposit and withdrawal records",
            "P2P read access only if you are a P2P advertiser (optional)",
        ),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER}),
        p2p="partial",
        ip_whitelist="optional",
        history_limits=(
            "Spot trades: queried in 7-day windows (no lookback cap stated in docs). "
            "Deposits/withdrawals: 30-day windows. P2P orders: last 180 days only and only for "
            "P2P advertisers (General Advertiser or above); normal P2P users must import the CSV export."
        ),
        region_notes=(
            "US and mainland-China IPs get 403. Use the regional host (api.bybit.eu, api.bybit.ae, ...) "
            "via base_url if your account lives on a regional site."
        ),
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.bybit.com"

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = None,  # type: ignore[assignment]
        base_url: Optional[str] = None,
    ) -> None:
        import time as _time

        # /v5/asset/deposit/query-record is limited to 100 req/min per UID -> default client paces at 0.65 s.
        super().__init__(
            credentials,
            http or HttpClient(min_interval=0.65),
            clock or _time.time,
            base_url,
        )

    # ------------------------------------------------------------------ transport
    def _sign(self, ts: str, payload: str) -> str:
        """HMAC_SHA256(secret, timestamp + apiKey + recvWindow + (queryString | jsonBody)), lowercase hex."""
        return hmac_hex(self.credentials["api_secret"], ts + self.credentials["api_key"] + RECV_WINDOW + payload)

    def _call(self, method: str, path: str, params: Optional[dict] = None, body: Optional[dict] = None,
              auth: bool = True) -> Any:
        method = method.upper()
        if method != "GET" and not (method == "POST" and path in _READ_ONLY_POSTS):
            raise SourceError(f"refusing {method} {path}: this connector is read-only")
        # safe="%" keeps Bybit's already-percent-encoded nextPageCursor intact (no double encoding).
        query = urlencode(params or {}, safe="%")
        body_text = json.dumps(body, separators=(",", ":")) if body is not None else None
        headers: dict[str, str] = {}
        if auth:
            self.require_credentials()
            ts = str(epoch_ms(self.clock()))
            headers = {
                "X-BAPI-API-KEY": self.credentials["api_key"],
                "X-BAPI-TIMESTAMP": ts,
                "X-BAPI-RECV-WINDOW": RECV_WINDOW,
                "X-BAPI-SIGN": self._sign(ts, body_text if body_text is not None else query),
            }
        if body_text is not None:
            headers["Content-Type"] = "application/json"
        resp = self.http.send(HttpRequest(method, self.base_url + path, query, headers, body_text))
        try:
            data = json.loads(resp.text, parse_float=Decimal) if resp.text else {}
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON response: {resp.text[:120]!r}")
        if not isinstance(data, dict):
            raise ApiError(resp.status, None, "unexpected response shape")
        code = data.get("retCode", data.get("ret_code", 0))
        msg = str(data.get("retMsg", data.get("ret_msg", "")))
        if code not in (0, "0"):
            self._raise(int(code), msg, resp.status)
        return data.get("result", {})

    @staticmethod
    def _raise(code: int, msg: str, status: int) -> None:
        if code == 10002:
            raise AuthError(f"Bybit 10002: request time outside recv_window. Check this machine's clock (NTP). {msg}")
        if code in _AUTH_CODES:
            raise AuthError(f"Bybit {code}: {msg}")
        if code in _PERM_CODES:
            raise SourcePermissionError(f"Bybit {code}: {msg}")
        if code in _RATE_CODES:
            raise RateLimitError(f"Bybit {code}: {msg}")
        raise ApiError(status, code, msg)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        res = self._call("GET", "/v5/market/time", auth=False)
        server_ms = int(Decimal(str(res.get("timeNano", 0))) // 1_000_000) if res.get("timeNano") else int(res.get("timeSecond", 0)) * 1000
        return {"ok": True, "server_time": from_ms(server_ms).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "skew_ms": int(self.clock() * 1000) - server_ms}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        r = self._call("GET", "/v5/user/query-api")
        perms: Mapping[str, list] = r.get("permissions") or {}
        found = sorted(f"{grp}:{p}" for grp, items in perms.items() for p in (items or []))
        read_only = r.get("readOnly")
        risky: list[str] = []
        warnings: list[str] = []
        if read_only != 1:
            risky.append("read_write_key (readOnly=0): key can place orders / move funds. Create a Read-Only key instead")
            for grp, items in perms.items():
                bad = _RISKY_PERMISSIONS.get(grp, set())
                for p in items or []:
                    if bad is None or p in bad:
                        risky.append(f"{grp}:{p}")
        elif any(g in perms and perms[g] for g in ("ContractTrade", "Spot", "Wallet", "Derivatives", "Options")):
            warnings.append(
                "readOnly=1: Bybit still lists permission groups such as Spot/Wallet on read-only keys; "
                "with readOnly=1 they should be view-only (not verified against a live key)."
            )
        if not r.get("ips"):
            days = r.get("deadlineDay")
            warnings.append("No IP address is bound to this key. Bind the CeeLedger server IP"
                            + (f" (key currently expires in {days} day(s))." if isinstance(days, int) and days > 0 else "."))
        if not perms.get("FiatP2P"):
            warnings.append("Key has no P2P permission: P2P order history is not importable via API "
                            "(Bybit's P2P API is advertiser-only). Use the P2P CSV export.")
        if r.get("isMaster") is False:
            warnings.append("Sub-account key: Bybit only returns withdrawal records for the master UID's key.")
        return VerifyResult(
            ok=True,
            account_label=f"UID {r.get('userID', '')}".strip(),
            permissions_found=[f"readOnly={read_only}"] + found,
            risky_permissions=risky,
            warnings=warnings,
            message="Key accepted." if not risky else "Key accepted but has write/transfer rights - replace it with a Read-Only key.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.TRADE:
            yield from self._fetch_trades(since, until)
        elif kind == Kind.DEPOSIT:
            yield from self._fetch_deposits(since, until)
        elif kind == Kind.WITHDRAWAL:
            yield from self._fetch_withdrawals(since, until)
        elif kind == Kind.P2P_ORDER:
            yield from self._fetch_p2p(since, until)
        else:
            raise SourceError(f"bybit does not provide {kind.value}")

    # ------------------------------------------------------------------ paging helper
    def _cursor_pages(self, path: str, params: dict, list_key: str) -> Iterator[dict]:
        cursor: Optional[str] = None
        seen: set[str] = set()
        for _ in range(10_000):
            q = dict(params)
            if cursor:
                q["cursor"] = cursor
            res = self._call("GET", path, q)
            rows = res.get(list_key) or []
            for row in rows:
                yield row
            cursor = res.get("nextPageCursor") or ""
            if not rows or not cursor or cursor in seen:
                return
            seen.add(cursor)

    # ------------------------------------------------------------------ trades
    def _fetch_trades(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: endTime - startTime must be <= 7 days, otherwise only a 7-day slice is returned.
        for start, end in iter_windows(since, until, 7):
            rows = list(self._cursor_pages(
                "/v5/execution/list",
                {"category": "spot", "limit": 100, "startTime": to_ms(start), "endTime": to_ms(end) - 1},
                "list",
            ))
            events = [e for e in (self._trade(r) for r in rows) if e and since <= e.ts < until]
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _trade(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ms(r.get("execTime"))
        if ts is None or not r.get("execId"):
            return None
        side = Side.BUY if str(r.get("side", "")).lower() == "buy" else Side.SELL
        base, quote = _split_symbol(str(r.get("symbol", "")))
        fee_coin = r.get("feeCurrency") or self._spot_fee_currency(r, side, base, quote)
        fee = _dec(r.get("execFee"))
        return LedgerEvent(
            source="bybit", kind=Kind.TRADE, external_id=str(r["execId"]), ts=ts, side=side,
            base_asset=base, base_qty=_dec(r.get("execQty")),
            quote_asset=quote, quote_qty=_dec(r.get("execValue")), price=_dec(r.get("execPrice")),
            fee_asset=fee_coin if fee is not None else None, fee_qty=fee,
            payment_reference=str(r.get("orderId") or "") or None,
            raw=r,
        )

    @staticmethod
    def _spot_fee_currency(r: dict, side: Side, base: str, quote: Optional[str]) -> Optional[str]:
        """Bybit 'Spot Fee Currency Instruction' (enum page) used when feeCurrency is empty."""
        rate = _dec(r.get("feeRate"))
        if rate is None:
            return None
        if rate > 0:
            return base if side == Side.BUY else quote
        if r.get("isMaker"):
            return quote if side == Side.BUY else base
        return base if side == Side.BUY else quote

    # ------------------------------------------------------------------ deposits / withdrawals
    @staticmethod
    def _deposit_status(code: Any) -> str:
        c = int(code) if str(code).lstrip("-").isdigit() else 0
        if c in (3, 10012, 70012):
            return "completed"
        if c == 4:
            return "failed"
        if c == 70011:
            return "cancelled"     # credited then rolled back by a chain reorg
        return "pending"           # 0 unknown, 1, 2, 7, 10011, 70013

    def _fetch_deposits(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: endTime - startTime must be < 30 days. Use 29-day windows.
        for start, end in iter_windows(since, until, 29):
            rows = list(self._cursor_pages(
                "/v5/asset/deposit/query-record",
                {"limit": 50, "startTime": to_ms(start), "endTime": to_ms(end) - 1},
                "rows",
            ))
            events = []
            for r in rows:
                # successAt is empty while a deposit is unconfirmed; fall back to the window start.
                ts = _ms(r.get("successAt")) or start
                if not (since <= ts < until):
                    continue
                ext = str(r.get("id") or r.get("txID") or "")
                if not ext:
                    continue
                events.append(LedgerEvent(
                    source="bybit", kind=Kind.DEPOSIT, external_id=ext, ts=ts,
                    base_asset=str(r.get("coin", "")).upper() or None, base_qty=_dec(r.get("amount")),
                    fee_asset=(str(r.get("coin", "")).upper() or None) if _dec(r.get("depositFee")) else None,
                    fee_qty=_dec(r.get("depositFee")),
                    status=self._deposit_status(r.get("status")),
                    tx_hash=r.get("txID") or None, address=r.get("toAddress") or None,
                    network=r.get("chain") or None,
                    counterparty=r.get("fromAddress") or None,
                    raw=r,
                ))
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    @staticmethod
    def _withdraw_status(s: Any) -> str:
        s = str(s)
        if s in ("success", "BlockchainConfirmed"):
            return "completed"
        if s == "CancelByUser":
            return "cancelled"
        if s in ("Reject", "Fail"):
            return "failed"
        return "pending"           # SecurityCheck, Pending, MoreInformationRequired, Unknown, Turkey review states

    def _fetch_withdrawals(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for start, end in iter_windows(since, until, 29):
            rows = list(self._cursor_pages(
                "/v5/asset/withdraw/query-record",
                {"withdrawType": 2, "limit": 50, "startTime": to_ms(start), "endTime": to_ms(end) - 1},
                "rows",
            ))
            events = []
            for r in rows:
                ts = _ms(r.get("createTime"))
                ext = str(r.get("withdrawId") or r.get("txID") or "")
                if ts is None or not ext or not (since <= ts < until):
                    continue
                coin = str(r.get("coin", "")).upper() or None
                events.append(LedgerEvent(
                    source="bybit", kind=Kind.WITHDRAWAL, external_id=ext, ts=ts,
                    base_asset=coin, base_qty=_dec(r.get("amount")),
                    fee_asset=coin if _dec(r.get("withdrawFee")) is not None else None,
                    fee_qty=_dec(r.get("withdrawFee")),
                    status=self._withdraw_status(r.get("status")),
                    tx_hash=r.get("txID") or None, address=r.get("toAddress") or None,
                    network=r.get("chain") or None,
                    raw=r,
                ))
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    # ------------------------------------------------------------------ P2P (advertiser-only)
    @staticmethod
    def _p2p_status(code: Any) -> str:
        c = int(code) if str(code).isdigit() else -1
        if c == 50:
            return "completed"
        if c in (40, 80):
            return "cancelled"
        if c == 70:
            return "failed"
        return "pending"           # 5, 10, 20, 30 (appeal), 60, 90, 100, 110

    def _fetch_p2p(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        """POST /v5/p2p/order/simplifyList. Only General Advertisers or above may call the P2P API.

        beginTime/endTime formats are not specified in the docs, so they are NOT sent: we page the
        default window (90 days, max 180) and filter by createDate client-side.
        """
        size, page, fetched, events = 30, 1, 0, []
        while page <= 2_000:
            try:
                res = self._call("POST", "/v5/p2p/order/simplifyList", body={"page": page, "size": size})
            except (ApiError, SourcePermissionError) as e:
                raise SourcePermissionError(
                    f"{e}. Bybit's P2P API is only available to P2P advertisers (General Advertiser or above); "
                    "regular P2P users should import the P2P CSV export instead."
                ) from e
            items = res.get("items") or []
            for r in items:
                ev = self._p2p_order(r)
                if ev and since <= ev.ts < until:
                    events.append(ev)
            fetched += len(items)
            total = res.get("count")
            if not items or (isinstance(total, int) and fetched >= total) or (not isinstance(total, int) and len(items) < size):
                break
            page += 1
        yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _p2p_order(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ms(r.get("createDate"))
        if ts is None or not r.get("id"):
            return None
        fiat_amount = _dec(r.get("amount"))
        price = _dec(r.get("price"))
        qty = _dec(r.get("notifyTokenQuantity"))
        if qty is None and fiat_amount is not None and price:
            qty = fiat_amount / price
        # side 0 = Buy, 1 = Sell (docs; assumed to be from the querying user's point of view).
        side = Side.BUY if r.get("side") == 0 else Side.SELL
        fee = _dec(r.get("fee"))
        return LedgerEvent(
            source="bybit", kind=Kind.P2P_ORDER, external_id=str(r["id"]), ts=ts, side=side,
            base_asset=str(r.get("tokenId", "")).upper() or None, base_qty=qty,
            quote_asset=str(r.get("currencyId", "")).upper() or None, quote_qty=fiat_amount, price=price,
            fee_asset=(str(r.get("tokenId", "")).upper() or None) if fee else None, fee_qty=fee,
            status=self._p2p_status(r.get("status")),
            counterparty=r.get("targetNickName") or None,
            payment_reference=str(r["id"]),
            raw=r,
        )


CONNECTOR = BybitConnector
