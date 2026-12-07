"""Bitget (classic account, REST v2) read-only connector.

Docs used (read 2026-12-07):
  * Signing/limits  https://www.bitget.com/docs/classic/rest-api
  * Key info        https://www.bitget.com/docs/catalog/classic-spot-account/classic-spot-account   GET /api/v2/spot/account/info
  * Spot fills      https://www.bitget.com/docs/catalog/classic-spot-trade/classic-spot-trade       GET /api/v2/spot/trade/fills
  * Deposits        ... classic-spot-account                                                        GET /api/v2/spot/wallet/deposit-records
  * Withdrawals     ... classic-spot-account                                                        GET /api/v2/spot/wallet/withdrawal-records
  * P2P (merchants) https://www.bitget.com/api-doc/common/p2p/Get-P2P-Order-List (mirrored copy)    GET /api/v2/p2p/orderList
  * Server time     GET /api/v2/public/time
  * Error codes     https://www.bitget.com/docs/classic/error-code/restapi

READ-ONLY GUARANTEE: ``_get`` is the only transport helper and it only issues GET.

NOTE: accounts upgraded to Bitget's Unified Trading Account (UTA) use /api/v3/* endpoints; this
connector targets the classic v2 endpoints (Bitget documents the classic account as maintenance mode).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterator, Mapping, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ..core.http import HttpClient, HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import from_ms, from_s, hmac_b64, to_ms

# Codes from https://www.bitget.com/docs/classic/error-code/restapi
_AUTH_CODES = {"40001", "40002", "40003", "40005", "40006", "40007", "40008", "40009", "40010", "40011",
               "40012", "40013", "40018", "40035", "40036", "40037", "40038"}
_PERM_CODES = {"40014"}

# 'authorities' codes from GET /api/v2/spot/account/info that are READ-ONLY (docs: "Read only: ...")
_READ_AUTH = {"coor", "cpor", "stor", "smor", "ttor", "wtor", "taxr", "chor", "p2pr", "pllr"}
# Documented read/write codes. taxw (tax report) cannot move funds so it is not flagged.
_WRITE_AUTH = {
    "coow": "futures orders (write)", "cpow": "futures positions (write)", "stow": "spot trade (write)",
    "smow": "margin trade (write)", "ttow": "copy trading (write)", "wtow": "wallet transfer (write)",
    "wwow": "wallet WITHDRAWAL (write)", "chow": "sub-account management (write)",
    "p2p": "P2P read/write (can mark orders paid, edit ads)", "pllw": "pledge loan (write)",
}
_BENIGN_WRITE = {"taxw"}

PAGE_LIMIT = 100   # documented maximum for fills / wallet records / P2P orders

_QUOTES = ("USDT", "USDC", "USDE", "EUR", "BRL", "TRY", "BTC", "ETH", "BGB", "DAI", "NGN")


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _ts(v: Any) -> Optional[datetime]:
    """Bitget documents some timestamps as seconds and others as ms. Real responses use ms; accept both."""
    if v in (None, "", "0", 0):
        return None
    try:
        n = Decimal(str(v))
    except InvalidOperation:
        return None
    return from_ms(int(n)) if n >= Decimal("100000000000") else from_s(int(n))


def _split_symbol(symbol: str) -> tuple[str, Optional[str]]:
    for q in sorted(_QUOTES, key=len, reverse=True):
        if symbol.endswith(q) and len(symbol) > len(q):
            return symbol[: -len(q)], q
    return symbol, None


def _min_id(rows: list[dict], key: str) -> Optional[str]:
    ids = [str(r.get(key)) for r in rows if r.get(key) not in (None, "")]
    if not ids:
        return None
    return str(min(int(i) for i in ids)) if all(i.isdigit() for i in ids) else ids[-1]


class BitgetConnector(Connector):
    info = SourceInfo(
        slug="bitget",
        name="Bitget",
        docs_url="https://www.bitget.com/docs/classic/rest-api",
        auth_fields=(
            AuthField("api_key", "API key"),
            AuthField("api_secret", "Secret key", secret=True),
            AuthField("passphrase", "API passphrase", secret=True,
                      help="The passphrase YOU typed when creating the key. It cannot be recovered."),
        ),
        required_permissions=(
            "Permission: Read-only (do NOT tick Trade, Transfer or Withdraw)",
            "P2P read ('p2pr') only if you are a verified P2P merchant (optional)",
        ),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER}),
        p2p="partial",
        ip_whitelist="optional",
        history_limits=(
            "Spot fills: last 90 days only (older data must be exported from the website). "
            "Deposits/withdrawals: queried in 30-day windows (no lookback cap stated). "
            "P2P orders: merchants only, 90-day windows; normal P2P users must import the CSV export."
        ),
        region_notes="Targets the classic-account v2 API. Unified Trading Account (v3) accounts are not covered yet.",
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.bitget.com"

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = None,  # type: ignore[assignment]
        base_url: Optional[str] = None,
    ) -> None:
        import time as _time

        # Docs: wallet/trade history endpoints allow 10 requests/s per UID -> 0.15 s spacing is safe.
        super().__init__(credentials, http or HttpClient(min_interval=0.15), clock or _time.time, base_url)

    # ------------------------------------------------------------------ transport
    def _sign(self, ts: str, method: str, path: str, query: str, body: str = "") -> str:
        """base64(HMAC_SHA256(secret, timestamp + METHOD + requestPath + ('?' + query) + body))."""
        pre = ts + method.upper() + path + (f"?{query}" if query else "") + body
        return hmac_b64(self.credentials["api_secret"], pre)

    def _get(self, path: str, params: Optional[dict] = None, auth: bool = True) -> Any:
        query = urlencode(params or {})
        headers = {"Content-Type": "application/json", "locale": "en-US"}
        if auth:
            self.require_credentials()
            ts = str(int(self.clock() * 1000))
            headers.update({
                "ACCESS-KEY": self.credentials["api_key"],
                "ACCESS-SIGN": self._sign(ts, "GET", path, query),
                "ACCESS-TIMESTAMP": ts,
                "ACCESS-PASSPHRASE": self.credentials["passphrase"],
            })
        resp = self.http.send(HttpRequest("GET", self.base_url + path, query, headers, None))
        try:
            data = json.loads(resp.text, parse_float=Decimal) if resp.text else {}
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON response: {resp.text[:120]!r}")
        if not isinstance(data, dict):
            raise ApiError(resp.status, None, "unexpected response shape")
        code = str(data.get("code", "00000"))
        if code != "00000":
            self._raise(code, str(data.get("msg", "")), resp.status)
        return data.get("data")

    @staticmethod
    def _raise(code: str, msg: str, status: int) -> None:
        if code in ("40008", "40010"):
            raise AuthError(f"Bitget {code}: {msg}. Check this machine's clock (must be within 30 s of Bitget).")
        if code == "40018" or code == "40038":
            raise AuthError(f"Bitget {code}: {msg}. The server IP is not in the key's IP whitelist.")
        if code in _AUTH_CODES:
            raise AuthError(f"Bitget {code}: {msg}")
        if code in _PERM_CODES:
            raise SourcePermissionError(f"Bitget {code}: {msg}")
        if code == "429":
            raise RateLimitError(f"Bitget 429: {msg}")
        raise ApiError(status, code, msg)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        d = self._get("/api/v2/public/time", auth=False) or {}
        server_ms = int(d.get("serverTime", 0))
        return {"ok": True, "server_time": from_ms(server_ms).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "skew_ms": int(self.clock() * 1000) - server_ms}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        d = self._get("/api/v2/spot/account/info") or {}
        auths = [str(a) for a in (d.get("authorities") or [])]
        risky = [f"{a}: {_WRITE_AUTH[a]}" for a in auths if a in _WRITE_AUTH]
        # unknown write-looking codes are treated as risky (conservative)
        risky += [f"{a}: unrecognised write permission" for a in auths
                  if a not in _WRITE_AUTH and a not in _READ_AUTH and a not in _BENIGN_WRITE and a.endswith("w")]
        warnings: list[str] = []
        if not d.get("ips"):
            warnings.append("No IP whitelist on this key. Bind the CeeLedger server IP in Bitget API Management.")
        if "p2pr" not in auths and "p2p" not in auths:
            warnings.append("Key has no P2P read permission: P2P orders are only importable by verified merchants. "
                            "Normal users should import the P2P CSV export.")
        return VerifyResult(
            ok=True,
            account_label=f"UID {d.get('userId', '')}".strip(),
            permissions_found=sorted(auths),
            risky_permissions=risky,
            warnings=warnings,
            message="Key accepted." if not risky else "Key accepted but has write/transfer/withdraw rights - replace it with a Read-only key.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.TRADE:
            yield from self._fetch_fills(since, until)
        elif kind == Kind.DEPOSIT:
            yield from self._fetch_wallet("/api/v2/spot/wallet/deposit-records", Kind.DEPOSIT, since, until)
        elif kind == Kind.WITHDRAWAL:
            yield from self._fetch_wallet("/api/v2/spot/wallet/withdrawal-records", Kind.WITHDRAWAL, since, until)
        elif kind == Kind.P2P_ORDER:
            yield from self._fetch_p2p(since, until)
        else:
            raise SourceError(f"bitget does not provide {kind.value}")

    # ------------------------------------------------------------------ id-cursor paging
    def _id_pages(self, path: str, params: dict, cursor_key: str, extract: Callable[[Any], list]) -> Iterator[dict]:
        """Walk newest -> oldest using idLessThan. Stops on a short page, no progress, or no id."""
        cursor: Optional[str] = None
        limit = int(params["limit"])
        for _ in range(10_000):
            q = dict(params)
            if cursor:
                q["idLessThan"] = cursor
            rows = extract(self._get(path, q))
            yield from rows
            nxt = _min_id(rows, cursor_key)
            if len(rows) < limit or nxt is None or nxt == cursor:
                return
            cursor = nxt

    # ------------------------------------------------------------------ spot fills
    def _fetch_fills(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: only the last 90 days are available; startTime..endTime must not exceed 90 days.
        floor = datetime.fromtimestamp(self.clock(), tz=timezone.utc) - timedelta(days=90) + timedelta(hours=1)
        since = max(since, floor)
        for start, end in iter_windows(since, until, 89):
            rows = self._id_pages(
                "/api/v2/spot/trade/fills",
                {"startTime": to_ms(start), "endTime": to_ms(end) - 1, "limit": PAGE_LIMIT},
                "tradeId", lambda d: list(d or []),
            )
            events, seen = [], set()
            for r in rows:
                ev = self._fill(r)
                if ev and ev.external_id not in seen and since <= ev.ts < until:
                    seen.add(ev.external_id)
                    events.append(ev)
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _fill(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ts(r.get("cTime"))
        if ts is None or not r.get("tradeId"):
            return None
        base, quote = _split_symbol(str(r.get("symbol", "")))
        fd = r.get("feeDetail")
        fd = fd[0] if isinstance(fd, list) and fd else fd
        fee_coin = fee = None
        if isinstance(fd, dict):
            fee_coin = fd.get("feeCoin") or None
            raw_fee = _dec(fd.get("totalFee"))
            fee = abs(raw_fee) if raw_fee is not None else None      # Bitget reports fees as negative numbers
        return LedgerEvent(
            source="bitget", kind=Kind.TRADE, external_id=str(r["tradeId"]), ts=ts,
            side=Side.BUY if str(r.get("side", "")).lower() == "buy" else Side.SELL,
            base_asset=base, base_qty=_dec(r.get("size")),
            quote_asset=quote, quote_qty=_dec(r.get("amount")), price=_dec(r.get("priceAvg")),
            fee_asset=fee_coin if fee is not None else None, fee_qty=fee,
            payment_reference=str(r.get("orderId") or "") or None,
            raw=r,
        )

    # ------------------------------------------------------------------ deposits / withdrawals
    @staticmethod
    def _wallet_status(s: Any) -> str:
        s = str(s).lower()
        return {"success": "completed", "fail": "failed", "pending": "pending"}.get(s, "pending")

    def _fetch_wallet(self, path: str, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # startTime/endTime are REQUIRED. Max interval is not stated for these endpoints -> 30-day windows.
        for start, end in iter_windows(since, until, 30):
            rows = self._id_pages(
                path, {"startTime": to_ms(start), "endTime": to_ms(end) - 1, "limit": PAGE_LIMIT},
                "orderId", lambda d: list(d or []),
            )
            events = []
            for r in rows:
                ts = _ts(r.get("cTime"))
                ext = str(r.get("orderId") or "")
                if ts is None or not ext or not (since <= ts < until):
                    continue
                coin = str(r.get("coin", "")).upper() or None
                on_chain = r.get("dest") != "internal_transfer"
                fee = _dec(r.get("fee")) if kind == Kind.WITHDRAWAL else None
                events.append(LedgerEvent(
                    source="bitget", kind=kind, external_id=ext, ts=ts,
                    base_asset=coin, base_qty=_dec(r.get("size")),
                    fee_asset=coin if fee is not None else None, fee_qty=fee,
                    status=self._wallet_status(r.get("status")),
                    tx_hash=(r.get("tradeId") or None) if on_chain else None,
                    network=(r.get("chain") or None) if on_chain else None,
                    address=(r.get("toAddress") or None) if on_chain else None,
                    # internal transfers carry a UID / e-mail / phone instead of an address
                    counterparty=None if on_chain else ((r.get("fromAddress") if kind == Kind.DEPOSIT else r.get("toAddress")) or None),
                    raw=r,
                ))
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    # ------------------------------------------------------------------ P2P (verified merchants only)
    @staticmethod
    def _p2p_status(s: Any) -> str:
        s = str(s).lower()
        if s == "completed":
            return "completed"
        if s == "cancelled":
            return "cancelled"
        return "pending"            # pending_pay, paid (coins to be released), appeal

    def _fetch_p2p(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        """GET /api/v2/p2p/orderList - merchant endpoint, max 90 days between startTime and endTime."""
        for start, end in iter_windows(since, until, 89):
            events: list[LedgerEvent] = []
            cursor: Optional[str] = None
            for _ in range(10_000):
                q = {"startTime": to_ms(start), "endTime": to_ms(end) - 1, "limit": PAGE_LIMIT}
                if cursor:
                    q["idLessThan"] = cursor
                try:
                    d = self._get("/api/v2/p2p/orderList", q) or {}
                except (ApiError, SourcePermissionError) as e:
                    raise SourcePermissionError(
                        f"{e}. Bitget's P2P order API is only available to verified P2P merchants; "
                        "regular P2P users should import the P2P CSV export instead."
                    ) from e
                rows = d.get("orderList") or []
                for r in rows:
                    ev = self._p2p_order(r)
                    if ev and since <= ev.ts < until:
                        events.append(ev)
                nxt = d.get("minOrderId") or None
                if len(rows) < PAGE_LIMIT or not nxt or nxt == cursor:
                    break
                cursor = str(nxt)
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _p2p_order(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ts(r.get("cTime") or r.get("ctime"))
        ext = str(r.get("orderId") or r.get("orderNo") or "")
        if ts is None or not ext:
            return None
        pay = r.get("paymentInfo") or {}
        return LedgerEvent(
            source="bitget", kind=Kind.P2P_ORDER, external_id=ext, ts=ts,
            # side is relative to the merchant that owns the key (assumed; docs say only 'buy/sell')
            side=Side.BUY if str(r.get("side", "")).lower() == "buy" else Side.SELL,
            base_asset=str(r.get("coin", "")).upper() or None, base_qty=_dec(r.get("count")),
            quote_asset=str(r.get("fiat", "")).upper() or None, quote_qty=_dec(r.get("amount")),
            price=_dec(r.get("price")),
            status=self._p2p_status(r.get("status")),
            payment_method=pay.get("paymethodName") or None,
            payment_reference=str(r.get("orderNo") or ext),
            raw=r,
        )


CONNECTOR = BitgetConnector
