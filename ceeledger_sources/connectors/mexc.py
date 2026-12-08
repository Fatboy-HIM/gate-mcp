"""MEXC (spot v3 REST) read-only connector.

Docs used (read 2026-12-07/08, https://www.mexc.com/api-docs/spot-v3/ - formerly mexcdevelop.github.io/apidocs):
  * Intro / signing / limits  .../spot-v3/introduction          (X-MEXC-APIKEY header, HMAC SHA256 hex ``signature``)
  * Server time               GET /api/v3/time
  * Account information       GET /api/v3/account               (canTrade / canWithdraw / canDeposit, permissions)
  * Exchange information      GET /api/v3/exchangeInfo          (public; symbol -> baseAsset/quoteAsset)
  * Account trade list        GET /api/v3/myTrades              (per symbol; only the last month is queryable)
  * Deposit history           GET /api/v3/capital/deposit/hisrec    (max 90 days back)
  * Withdraw history          GET /api/v3/capital/withdraw/history  (max 90 days back)
  * Enums                     .../spot-v3/public-api-definitions    (deposit / withdraw status codes)
  * P2P order list            GET /api/v3/fiat/market/order/paginationV2  (.../api-docs/p2p/..., verified
                              P2P merchants only, permission "P2P Account Read")

READ-ONLY GUARANTEE: ``_get`` is the only transport helper and it only issues GET.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterator, Mapping, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, SourceError
from ..core.http import HttpClient, HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import from_ms, hmac_hex, to_ms

TRADE_LIMIT = 1000        # myTrades: "Default 10; max 1000"
WALLET_LIMIT = 1000       # deposit/withdraw: "default:1000, max:1000"
P2P_LIMIT = 100           # P2P page size is not documented; 100 is requested, any size is accepted
RECV_WINDOW = 5000        # documented default
_QUOTES = ("USDT", "USDC", "BTC", "ETH", "EUR", "TRY", "BRL", "MX", "NGN")

# deposit status (public-api-definitions): 1 SMALL 2 TIME_DELAY 3 LARGE_DELAY 4 PENDING 5 SUCCESS 6 AUDITING
# 7 REJECTED 8 REFUND 9 PRE_SUCCESS 10 INVALID 11 RESTRICTED 12 COMPLETED
_DEP_DONE = {"5", "12"}
_DEP_FAILED = {"7", "10", "11"}
_DEP_CANCELLED = {"8"}
# withdraw status: 1 APPLY 2 AUDITING 3 WAIT 4 PROCESSING 5 WAIT_PACKAGING 6 WAIT_CONFIRM 7 SUCCESS 8 FAILED
# 9 CANCEL 10 MANUAL
_WD_DONE = {"7"}
_WD_FAILED = {"8"}
_WD_CANCELLED = {"9"}


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _ms(v: Any) -> Optional[datetime]:
    if v in (None, "", 0, "0"):
        return None
    try:
        return from_ms(int(v))
    except (ValueError, OverflowError):
        return None


def _split_symbol(symbol: str) -> tuple[str, Optional[str]]:
    for q in sorted(_QUOTES, key=len, reverse=True):
        if symbol.endswith(q) and len(symbol) > len(q):
            return symbol[: -len(q)], q
    return symbol, None


class MexcConnector(Connector):
    info = SourceInfo(
        slug="mexc",
        name="MEXC",
        docs_url="https://www.mexc.com/api-docs/spot-v3/introduction",
        auth_fields=(
            AuthField("api_key", "Access key"),
            AuthField("api_secret", "Secret key", secret=True),
            AuthField("symbols", "Trading pairs to import (optional)", required=False,
                      help="Comma-separated, e.g. BTCUSDT,ETHUSDT. MEXC only returns trades per pair; pairs are "
                           "otherwise guessed from your balances and recent deposits/withdrawals."),
        ),
        required_permissions=(
            "Account: Read (SPOT_ACCOUNT_READ) - do NOT tick Trade/Order",
            "Wallet: Withdraw Read (SPOT_WITHDRAW_READ) for deposit/withdrawal history - do NOT tick Withdraw",
            "P2P Account Read only if you are a verified P2P merchant (optional)",
        ),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER}),
        p2p="partial",
        ip_whitelist="optional",
        history_limits=(
            "Spot trades: last month only via API (MEXC web export covers up to 540 days). "
            "Deposits/withdrawals: at most 90 days back. "
            "P2P orders: verified merchants only, via the merchant API; normal P2P users must import the CSV."
        ),
        region_notes=("Keys without an IP whitelist expire after 90 days; renew them (My API Key > Action > Renew). "
                      "Trades are fetched per trading pair, so pairs you no longer hold may be missed unless you list "
                      "them in the 'symbols' field."),
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.mexc.com"

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = None,  # type: ignore[assignment]
        base_url: Optional[str] = None,
    ) -> None:
        import time as _time

        # UID weight budget is 500 per 10 s; deposit history weighs 10 -> 0.3 s spacing stays far below it.
        super().__init__(credentials, http or HttpClient(min_interval=0.3), clock or _time.time, base_url)
        self._symbol_map: Optional[dict[str, tuple[str, str]]] = None

    # ------------------------------------------------------------------ transport
    def _get(self, path: str, params: Optional[dict] = None, auth: bool = True) -> Any:
        items = [(k, v) for k, v in (params or {}).items() if v is not None]
        headers: dict[str, str] = {}
        if auth:
            self.require_credentials()
            items += [("recvWindow", RECV_WINDOW), ("timestamp", int(self.clock() * 1000))]
            query = urlencode(items)
            # totalParams = queryString (no body for GET); signature is appended LAST and is not signed itself.
            query += "&signature=" + hmac_hex(self.credentials["api_secret"], query)
            headers["X-MEXC-APIKEY"] = self.credentials["api_key"]
        else:
            query = urlencode(items)
        resp = self.http.send(HttpRequest("GET", self.base_url + path, query, headers, None))
        if resp.status == 418:
            raise RateLimitError("MEXC 418: IP banned for exceeding limits", None)
        try:
            data = json.loads(resp.text) if resp.text else {}
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON response: {resp.text[:120]!r}")
        if isinstance(data, dict) and "code" in data and str(data["code"]) not in ("0", "200"):
            self._raise(str(data["code"]), str(data.get("msg", "")), resp.status)
        if resp.status >= 400:
            raise ApiError(resp.status, None, resp.text[:200])
        return data

    @staticmethod
    def _raise(code: str, msg: str, status: int) -> None:
        low = msg.lower()
        if "signature" in low or "api key" in low or "apikey" in low or "api-key" in low:
            raise AuthError(f"MEXC {code}: {msg}")
        if "recvwindow" in low or "timestamp" in low:
            raise AuthError(f"MEXC {code}: {msg}. Check this machine's clock.")
        if "ip" in low.split() or "whitelist" in low:
            raise AuthError(f"MEXC {code}: {msg}. The server IP is not in the key's IP whitelist.")
        if status == 429:
            raise RateLimitError(f"MEXC {code}: {msg}")
        raise ApiError(status, code, msg)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        d = self._get("/api/v3/time", auth=False) or {}
        server_ms = int(d.get("serverTime", 0))
        return {"ok": True, "server_time": from_ms(server_ms).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "skew_ms": int(self.clock() * 1000) - server_ms}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        d = self._get("/api/v3/account") or {}
        risky, found = [], []
        for flag, label in (("canTrade", "trade"), ("canWithdraw", "withdraw")):
            val = d.get(flag)
            found.append(f"{flag}={str(val).lower()}")
            if val is True:
                risky.append(f"{label}: account reports {flag}=true")
        found.append(f"canDeposit={str(d.get('canDeposit')).lower()}")
        found += [f"type:{p}" for p in (d.get("permissions") or [])]
        warnings = []
        if risky:
            warnings.append("MEXC does not say whether canTrade/canWithdraw describe this key or the whole account. "
                            "Open MEXC > API Management and confirm only the read permissions are ticked.")
        warnings.append("MEXC keys without an IP whitelist expire after 90 days; add the CeeLedger server IP.")
        return VerifyResult(
            ok=True,
            account_label=f"{d.get('accountType', 'SPOT')} account",
            permissions_found=sorted(found),
            risky_permissions=risky,
            warnings=warnings,
            message="Key accepted." if not risky else
            "Key accepted, but the account reports trade/withdraw capability - confirm the key is Read-only.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.TRADE:
            yield from self._fetch_trades(since, until)
        elif kind == Kind.DEPOSIT:
            yield from self._fetch_wallet("/api/v3/capital/deposit/hisrec", Kind.DEPOSIT, since, until)
        elif kind == Kind.WITHDRAWAL:
            yield from self._fetch_wallet("/api/v3/capital/withdraw/history", Kind.WITHDRAWAL, since, until)
        elif kind == Kind.P2P_ORDER:
            yield from self._fetch_p2p(since, until)
        else:
            raise SourceError(f"mexc does not provide {kind.value}")

    # ------------------------------------------------------------------ generic window walker
    def _rows_in_window(self, path: str, base: dict, lo: int, hi: int, limit: int, depth: int = 0) -> Iterator[dict]:
        """startTime/endTime are inclusive ms. A full page means rows may be missing, and there is no cursor
        parameter, so the window is bisected until each part fits in one page."""
        rows = self._get(path, {**base, "startTime": lo, "endTime": hi, "limit": limit})
        rows = rows if isinstance(rows, list) else []
        if len(rows) >= limit and hi > lo and depth < 40:
            mid = (lo + hi) // 2
            yield from self._rows_in_window(path, base, lo, mid, limit, depth + 1)
            yield from self._rows_in_window(path, base, mid + 1, hi, limit, depth + 1)
        else:
            yield from rows

    # ------------------------------------------------------------------ wallet
    def _fetch_wallet(self, path: str, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: "can query 90 days data at most"; default/target window is 7 days -> 7-day windows.
        floor = datetime.fromtimestamp(self.clock(), tz=timezone.utc) - timedelta(days=90) + timedelta(hours=1)
        since = max(since, floor)
        conv = self._deposit if kind == Kind.DEPOSIT else self._withdrawal
        seen: set[str] = set()
        out: list[LedgerEvent] = []
        for start, end in iter_windows(since, until, 7):
            for r in self._rows_in_window(path, {}, to_ms(start), to_ms(end) - 1, WALLET_LIMIT):
                ev = conv(r)
                if ev and ev.external_id not in seen and since <= ev.ts < until:
                    seen.add(ev.external_id)
                    out.append(ev)
        yield from sorted(out, key=lambda e: (e.ts, e.external_id))

    @staticmethod
    def _deposit(r: dict) -> Optional[LedgerEvent]:
        ts, amt = _ms(r.get("insertTime")), _dec(r.get("amount"))
        if ts is None or amt is None:
            return None
        tx = r.get("txId") or ""
        # The docs list no deposit id, so the id is built from fields that never change after insertion.
        ext = f"{tx}|{r.get('coin', '')}|{r.get('address', '')}|{r.get('insertTime')}"
        st = str(r.get("status", ""))
        status = ("completed" if st in _DEP_DONE else "failed" if st in _DEP_FAILED
                  else "cancelled" if st in _DEP_CANCELLED else "pending")
        return LedgerEvent(
            source="mexc", kind=Kind.DEPOSIT, external_id=ext, ts=ts,
            base_asset=str(r.get("coin", "")).upper(), base_qty=amt, status=status,
            tx_hash=tx or None, address=r.get("address") or None, network=r.get("network") or None, raw=r,
        )

    @staticmethod
    def _withdrawal(r: dict) -> Optional[LedgerEvent]:
        ts, amt = _ms(r.get("applyTime")), _dec(r.get("amount"))
        if ts is None or amt is None or not r.get("id"):
            return None
        st = str(r.get("status", ""))
        status = ("completed" if st in _WD_DONE else "failed" if st in _WD_FAILED
                  else "cancelled" if st in _WD_CANCELLED else "pending")
        coin = str(r.get("coin", "")).upper()
        fee = _dec(r.get("transactionFee"))
        return LedgerEvent(
            source="mexc", kind=Kind.WITHDRAWAL, external_id=str(r["id"]), ts=ts,
            base_asset=coin, base_qty=amt,
            # the docs do not name the fee currency; withdrawals charge the fee in the coin itself
            fee_asset=coin if fee is not None else None, fee_qty=fee,
            status=status, tx_hash=(r.get("txId") or r.get("transHash") or None),
            address=r.get("address") or None, network=r.get("network") or None, raw=r,
        )

    # ------------------------------------------------------------------ trades
    def _load_symbol_map(self) -> dict[str, tuple[str, str]]:
        if self._symbol_map is None:
            d = self._get("/api/v3/exchangeInfo", auth=False) or {}
            self._symbol_map = {
                s["symbol"]: (s.get("baseAsset", ""), s.get("quoteAsset", ""))
                for s in (d.get("symbols") or []) if s.get("symbol")
            }
        return self._symbol_map

    def _candidate_symbols(self) -> list[str]:
        explicit = [s.strip().upper() for s in str(self.credentials.get("symbols", "")).split(",") if s.strip()]
        assets: set[str] = set()
        acct = self._get("/api/v3/account") or {}
        for b in acct.get("balances") or []:
            held = (_dec(b.get("free")) or 0) + (_dec(b.get("locked")) or 0)
            if held > 0:
                assets.add(str(b.get("asset", "")).upper())
        now = datetime.fromtimestamp(self.clock(), tz=timezone.utc)
        for path, conv in (("/api/v3/capital/deposit/hisrec", self._deposit),
                           ("/api/v3/capital/withdraw/history", self._withdrawal)):
            for start, end in iter_windows(now - timedelta(days=89), now, 7):
                for r in self._rows_in_window(path, {}, to_ms(start), to_ms(end) - 1, WALLET_LIMIT):
                    if r.get("coin"):
                        assets.add(str(r["coin"]).upper())
        smap = self._load_symbol_map() if assets else {}
        found = sorted(sym for sym, (base, _q) in smap.items() if base in assets)
        return sorted(set(explicit) | set(found))

    def _fetch_trades(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: "Only trades within the last month can be queried".
        floor = datetime.fromtimestamp(self.clock(), tz=timezone.utc) - timedelta(days=30) + timedelta(hours=1)
        since = max(since, floor)
        if since >= until:
            return
        symbols = self._candidate_symbols()
        smap = self._symbol_map or {}
        seen: set[str] = set()
        out: list[LedgerEvent] = []
        for sym in symbols:
            for r in self._symbol_trades(sym, since, until):
                ev = self._trade(r, smap)
                if ev and ev.external_id not in seen and since <= ev.ts < until:
                    seen.add(ev.external_id)
                    out.append(ev)
        yield from sorted(out, key=lambda e: (e.ts, e.external_id))

    def _symbol_trades(self, symbol: str, since: datetime, until: datetime) -> Iterator[dict]:
        base = {"symbol": symbol}
        try:
            yield from self._rows_in_window("/api/v3/myTrades", base, to_ms(since), to_ms(until) - 1, TRADE_LIMIT)
        except AuthError:
            raise
        except ApiError:
            # The docs give no maximum startTime..endTime span for myTrades; if a wide window is refused,
            # retry in 1-day windows rather than losing the symbol.
            for start, end in iter_windows(since, until, 1):
                yield from self._rows_in_window("/api/v3/myTrades", base, to_ms(start), to_ms(end) - 1, TRADE_LIMIT)

    @staticmethod
    def _trade(r: dict, smap: dict[str, tuple[str, str]]) -> Optional[LedgerEvent]:
        ts, px, qty = _ms(r.get("time")), _dec(r.get("price")), _dec(r.get("qty"))
        sym = str(r.get("symbol", ""))
        if ts is None or px is None or qty is None or not r.get("id"):
            return None
        base, quote = smap.get(sym) or _split_symbol(sym)
        return LedgerEvent(
            source="mexc", kind=Kind.TRADE, external_id=str(r["id"]), ts=ts,
            side=Side.BUY if r.get("isBuyer") else Side.SELL,
            base_asset=base or None, base_qty=qty, quote_asset=quote or None,
            quote_qty=_dec(r.get("quoteQty")) or px * qty, price=px,
            fee_asset=r.get("commissionAsset") or None, fee_qty=_dec(r.get("commission")), raw=r,
        )

    # ------------------------------------------------------------------ P2P (verified merchants only)
    def _fetch_p2p(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        seen: set[str] = set()
        out: list[LedgerEvent] = []
        # The docs state no maximum span for startTime..endTime; 30-day windows keep each scroll small.
        for start, end in iter_windows(since, until, 30):
            last_create: Optional[int] = None
            last_id: Optional[str] = None
            for _ in range(10_000):
                params = {"startTime": to_ms(start), "endTime": to_ms(end) - 1, "limit": P2P_LIMIT,
                          "lastCreateTime": last_create, "lastId": last_id}
                rows = self._p2p_rows(self._get("/api/v3/fiat/market/order/paginationV2", params))
                fresh = 0
                for r in rows:
                    ev = self._p2p(r)
                    if ev and ev.external_id not in seen and since <= ev.ts < until:
                        seen.add(ev.external_id)
                        out.append(ev)
                        fresh += 1
                if not rows or fresh == 0:
                    break
                tail = rows[-1]
                nxt = (int(tail.get("createTime") or 0), str(tail.get("advOrderNo") or ""))
                if nxt == (last_create, last_id) or not nxt[1]:
                    break
                last_create, last_id = nxt
        yield from sorted(out, key=lambda e: (e.ts, e.external_id))

    @staticmethod
    def _p2p_rows(payload: Any) -> list[dict]:
        """The list response shape is not shown in the docs; accept data as a list or as an object wrapping one."""
        data = payload.get("data") if isinstance(payload, dict) else payload
        if isinstance(data, dict):
            for key in ("list", "records", "rows", "data", "items"):
                if isinstance(data.get(key), list):
                    return data[key]
            return []
        return data if isinstance(data, list) else []

    @staticmethod
    def _p2p(r: dict) -> Optional[LedgerEvent]:
        ts, qty, amount, price = (_ms(r.get("createTime")), _dec(r.get("tradableQuantity")),
                                  _dec(r.get("amount")), _dec(r.get("price")))
        if ts is None or not r.get("advOrderNo"):
            return None
        state = str(r.get("state", "")).upper()
        status = ("completed" if state == "DONE" else "cancelled" if state in ("CANCEL", "TIMEOUT") else "pending")
        who = r.get("merchantInfo") or r.get("userInfo") or {}
        pay = (r.get("paymentInfo") or [{}])[0] or {}
        side = str(r.get("side", "")).upper()
        return LedgerEvent(
            source="mexc", kind=Kind.P2P_ORDER, external_id=str(r["advOrderNo"]), ts=ts,
            side=Side.BUY if side == "BUY" else Side.SELL if side == "SELL" else None,
            base_asset=(r.get("coinName") or None), base_qty=qty,
            quote_asset=(r.get("fiatUnit") or None), quote_qty=amount, price=price,
            status=status, counterparty=who.get("nickName") or None,
            payment_method=(str(pay["payMethod"]) if pay.get("payMethod") is not None else None),
            payment_reference=str(r["advOrderNo"]), raw=r,
        )


CONNECTOR = MexcConnector
