"""Quidax (Nigeria) read-only connector.

Docs: https://docs.quidax.io  (API reference + error reference, read 2026-12).
Base URL  https://openapi.quidax.io/exchange-open-api/api/v1
Auth      ``Authorization: Bearer <api_key>``
Limits    300 req/min on normal endpoints; HTTP 444 is the documented throttle signal.
Paging    ``per_page`` (default 50, max 100); next page / cursor comes back in the ``x-next-page``
          response header, empty when there is nothing more.

Only GET requests are ever issued. Nothing here can place an order, confirm a swap quotation or
move funds.

Mapping
  orders (state done)          -> Kind.TRADE         (side + executed volume + avg price; NGN is the
                                                      quote asset on *NGN markets)
  deposits                     -> Kind.DEPOSIT / Kind.FIAT_DEPOSIT
  withdraws                    -> Kind.WITHDRAWAL / Kind.FIAT_WITHDRAWAL
  swap_transactions            -> Kind.CONVERT       (instant swaps; NGN normalised to quote side)
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, UnsupportedError, ParseError
from ..core.http import HttpClient, HttpRequest, HttpResponse
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows

FIAT = {"NGN", "GHS", "USD", "KES", "ZAR", "EUR", "GBP"}
_PER_PAGE = 100
_WINDOW_DAYS = 170          # docs: "date range cannot exceed 180 days"
_MAX_PAGES = 5000           # runaway-loop guard


def _dec(v: Any) -> Optional[Decimal]:
    """Parse a Quidax number string. Accepts thousands separators ("1,619.82"). Never uses float."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, Decimal)):
        return Decimal(v)
    if isinstance(v, float):  # defensive: JSON numbers; go through repr so no binary artefacts
        return Decimal(repr(v))
    try:
        return Decimal(str(v).replace(",", "").strip())
    except InvalidOperation:
        raise ParseError(f"not a number: {str(v)[:40]!r}") from None


def _amount(obj: Any) -> Optional[Decimal]:
    """Quidax wraps values as ``{"unit": "USDT", "amount": "1.5"}``."""
    if isinstance(obj, dict):
        return _dec(obj.get("amount"))
    return _dec(obj)


_JAVA_DATE = re.compile(r"^[A-Z][a-z]{2} [A-Z][a-z]{2} \d{1,2} \d{2}:\d{2}:\d{2} (?:UTC|GMT) \d{4}$")


def _ts(v: Any) -> Optional[datetime]:
    """Quidax mixes ISO-8601 (``...Z`` / ``+01:00``) and ``Wed Feb 11 16:41:11 UTC 2026``."""
    if not v:
        return None
    s = str(v).strip()
    if _JAVA_DATE.match(s):
        s = re.sub(r" (?:UTC|GMT) ", " ", s)
        return datetime.strptime(s, "%a %b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _truthy(v: Any) -> bool:
    return v is True or str(v).lower() in ("1", "true")


class QuidaxConnector(Connector):
    info = SourceInfo(
        slug="quidax",
        name="Quidax",
        docs_url="https://docs.quidax.io",
        auth_fields=(
            AuthField("api_key", "API key (secret)", secret=True,
                      help="Quidax profile > API management > Create. Sent as 'Authorization: Bearer <key>'."),
            AuthField("user_id", "Account (optional)", secret=False, required=False,
                      help="Leave empty / 'me' for your own account, or a sub-account id."),
            AuthField("markets", "Markets filter (optional)", secret=False, required=False,
                      help="Comma-separated market ids, e.g. 'btcngn,usdtngn'. Only needed if the orders "
                           "endpoint refuses a call without a market (docs list it as a parameter)."),
        ),
        required_permissions=("None selectable: Quidax documents no per-key permission scopes",),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL,
                            Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL, Kind.CONVERT}),
        p2p="none",
        ip_whitelist="optional",
        history_limits=("Deposits/withdrawals are read in <=170-day windows (API cap 180 days per call). "
                        "No overall history cap is documented. Orders and swaps are read in full and "
                        "filtered locally by date."),
        region_notes="Nigeria-first exchange; NGN, GHS and USDT markets.",
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://openapi.quidax.io/exchange-open-api/api/v1"

    def __init__(self, credentials, http: Optional[HttpClient] = None, clock=None, base_url=None):
        # 300 requests/minute documented -> keep >= 0.2s between calls by default.
        kwargs = {} if clock is None else {"clock": clock}
        super().__init__(credentials, http or HttpClient(min_interval=0.25), base_url=base_url, **kwargs)
        self._wallets_cache: Optional[list[dict]] = None

    # ------------------------------------------------------------------ http plumbing
    @property
    def _uid(self) -> str:
        return (self.credentials.get("user_id") or "me").strip() or "me"

    def _headers(self, auth: bool = True) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if auth:
            h["Authorization"] = f"Bearer {self.credentials.get('api_key', '')}"
        return h

    def _request(self, path: str, params: Optional[list[tuple[str, str]]] = None,
                 auth: bool = True) -> HttpResponse:
        req = HttpRequest(
            method="GET",
            url=f"{self.base_url}{path}",
            query=urlencode(params or []),
            headers=self._headers(auth),
        )
        resp = self.http.send(req)
        self._check(resp)
        return resp

    @staticmethod
    def _check(resp: HttpResponse) -> None:
        if resp.status == 444:
            raise RateLimitError("Quidax rate limit (HTTP 444): max 300 requests/minute")
        body: Any = None
        try:
            body = resp.json()
        except ValueError:
            pass
        data = body.get("data") if isinstance(body, dict) else None
        code = data.get("code") if isinstance(data, dict) else None
        msg = (data.get("message") if isinstance(data, dict) else None) or \
              (body.get("message") if isinstance(body, dict) else None) or resp.text[:200]
        if resp.status >= 400:
            raise ApiError(resp.status, code, str(msg))
        # "Check the response body even when HTTP is 200" (error reference)
        if isinstance(body, dict) and body.get("status") == "error":
            raise ApiError(resp.status, code, str(msg))

    @staticmethod
    def _header(resp: HttpResponse, name: str) -> str:
        for k, v in resp.headers.items():
            if k.lower() == name:
                return str(v)
        return ""

    def _paged(self, path: str, params: list[tuple[str, str]], page_param: str) -> Iterator[dict]:
        """Follow ``x-next-page`` until it is empty. ``page_param`` is ``cursor`` for deposits and
        withdraws (error reference mentions "cursor is not valid") and ``page`` for orders/swaps."""
        nxt = ""
        seen: set[str] = set()
        for _ in range(_MAX_PAGES):
            q = list(params) + [("per_page", str(_PER_PAGE))]
            if nxt:
                q.append((page_param, nxt))
            resp = self._request(path, q)
            body = resp.json() or {}
            rows = body.get("data") or []
            if not isinstance(rows, list):
                return
            yield from rows
            nxt = self._header(resp, "x-next-page").strip()
            if not nxt or not rows or nxt in seen:
                return
            seen.add(nxt)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        # /markets sits in the public "Markets" section of the API reference; whether it needs a key
        # is not stated, so a 401 still proves the host is reachable.
        try:
            self._request("/markets", auth=False)
            return {"ok": True, "authenticated": False}
        except AuthError:
            return {"ok": True, "authenticated": False, "note": "host reachable; endpoint wants a key"}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        try:
            resp = self._request(f"/users/{self._uid}")
        except AuthError as e:
            return VerifyResult(ok=False, message=f"Quidax rejected the key: {e}")
        except ApiError as e:
            return VerifyResult(ok=False, message=str(e))
        d = (resp.json() or {}).get("data") or {}
        label = d.get("display_name") or d.get("sn") or d.get("id") or ""
        return VerifyResult(
            ok=True,
            account_label=str(label),
            permissions_found=["read:account"],
            risky_permissions=[],   # unknowable: Quidax exposes no scope information, so nothing is "found"
            warnings=[
                "Quidax documents no permission scopes for API keys, so CeeLedger cannot prove this key is "
                "read-only; assume it can trade and withdraw. CeeLedger only ever sends GET requests.",
                "Strongly recommended: restrict the key to the CeeLedger server IP in API management, and "
                "delete the key once the import is done if you do not need continuous sync.",
            ],
            message="Key accepted by GET /users/{me}.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind is Kind.TRADE:
            gen = self._trades()
        elif kind in (Kind.DEPOSIT, Kind.FIAT_DEPOSIT):
            gen = self._deposits(since, until, fiat=(kind is Kind.FIAT_DEPOSIT))
        elif kind in (Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL):
            gen = self._withdrawals(since, until, fiat=(kind is Kind.FIAT_WITHDRAWAL))
        elif kind is Kind.CONVERT:
            gen = self._swaps()
        else:
            raise UnsupportedError(f"quidax does not provide {kind.value}")
        seen: set[str] = set()
        for ev in gen:
            if ev is None or not (since <= ev.ts < until) or ev.external_id in seen:
                continue
            seen.add(ev.external_id)
            yield ev

    # ------------------------------------------------------------------ wallets
    def _wallets(self) -> list[dict]:
        if self._wallets_cache is None:
            resp = self._request(f"/users/{self._uid}/wallets")
            self._wallets_cache = (resp.json() or {}).get("data") or []
        return self._wallets_cache

    def _currencies(self, fiat: bool) -> list[str]:
        out = []
        for w in self._wallets():
            cur = str(w.get("currency") or "").lower()
            if not cur:
                continue
            is_fiat = (cur.upper() in FIAT) if w.get("is_crypto") is None else not _truthy(w.get("is_crypto"))
            if is_fiat == fiat and cur not in out:
                out.append(cur)
        return out

    # ------------------------------------------------------------------ trades (orders)
    def _trades(self) -> Iterator[LedgerEvent]:
        # /trades has no side field, so fills are rebuilt from completed orders instead.
        markets = [m.strip().lower() for m in (self.credentials.get("markets") or "").split(",") if m.strip()]
        for state in ("done", "partially_filled_before_cancelled"):
            for market in markets or [None]:
                params = [("state", state), ("order_by", "asc")]
                if market:
                    params.append(("market", market))
                for o in self._paged(f"/users/{self._uid}/orders", params, "page"):
                    yield self._order_event(o)

    def _order_event(self, o: dict) -> Optional[LedgerEvent]:
        market = o.get("market") or {}
        base = str(market.get("base_unit") or "").upper()
        quote = str(market.get("quote_unit") or "").upper()
        qty = _amount(o.get("executed_volume"))
        price = _amount(o.get("avg_price"))
        side = (o.get("side") or "").lower()
        ts = _ts(o.get("done_at")) or _ts(o.get("updated_at")) or _ts(o.get("created_at"))
        if not (base and quote and qty and qty > 0 and price is not None and side in ("buy", "sell") and ts and o.get("id")):
            return None
        # executed_volume is in BASE units; the doc example labels it with the quote unit, but its
        # numbers only reconcile against /trades when read as base (see research notes).
        return LedgerEvent(
            source="quidax", kind=Kind.TRADE, external_id=str(o["id"]), ts=ts,
            account_id=self._uid, side=Side(side),
            base_asset=base, base_qty=qty, quote_asset=quote, quote_qty=qty * price, price=price,
            status="completed", raw=o,
        )

    # ------------------------------------------------------------------ deposits / withdrawals
    def _dated(self, since: datetime, until: datetime):
        for a, b in iter_windows(since, until, _WINDOW_DAYS):
            yield [("start_date", _iso(a)), ("end_date", _iso(b))]

    def _deposits(self, since: datetime, until: datetime, fiat: bool) -> Iterator[LedgerEvent]:
        for cur in self._currencies(fiat):
            for win in self._dated(since, until):
                for extra in ([], [("type", "internal")]):
                    params = [("currency", cur), ("state", "accepted"), ("order_by", "asc")] + win + extra
                    for d in self._paged(f"/users/{self._uid}/deposits", params, "cursor"):
                        yield self._deposit_event(d, fiat, internal=bool(extra))

    def _deposit_event(self, d: dict, fiat: bool, internal: bool) -> Optional[LedgerEvent]:
        qty = _dec(d.get("amount"))
        ts = _ts(d.get("done_at")) or _ts(d.get("created_at"))
        cur = str(d.get("currency") or (d.get("wallet") or {}).get("currency") or "").upper()
        if not (qty is not None and ts and cur and d.get("id")):
            return None
        fee = _dec(d.get("fee"))
        pay = d.get("payment_address") or {}
        return LedgerEvent(
            source="quidax", kind=Kind.FIAT_DEPOSIT if fiat else Kind.DEPOSIT,
            external_id=str(d["id"]), ts=ts, account_id=self._uid,
            base_asset=cur, base_qty=qty,
            quote_asset="NGN" if cur == "NGN" else None, quote_qty=qty if cur == "NGN" else None,
            fee_asset=cur if fee else None, fee_qty=fee if fee else None,
            status="completed",
            tx_hash=d.get("txid") or None, address=pay.get("address") or None,
            network=pay.get("network") or None,
            payment_reference=d.get("reference") or None,
            raw=d,
        )

    def _withdrawals(self, since: datetime, until: datetime, fiat: bool) -> Iterator[LedgerEvent]:
        for cur in self._currencies(fiat):
            for win in self._dated(since, until):
                for extra in ([], [("type", "internal")]):
                    params = [("currency", cur), ("state", "done"), ("order_by", "asc")] + win + extra
                    for w in self._paged(f"/users/{self._uid}/withdraws", params, "cursor"):
                        yield self._withdraw_event(w, fiat)

    def _withdraw_event(self, w: dict, fiat: bool) -> Optional[LedgerEvent]:
        qty = _dec(w.get("amount"))
        ts = _ts(w.get("done_at")) or _ts(w.get("created_at"))
        cur = str(w.get("currency") or "").upper()
        if not (qty is not None and ts and cur and w.get("id")):
            return None
        fee = _dec(w.get("fee"))
        rtype = (w.get("recipient") or {}).get("type") or w.get("type") or ""
        details = (w.get("recipient") or {}).get("details") or {}
        internal = "internal" in str(rtype)
        # For internal transfers the "address" is the other user's e-mail: keep it in raw only.
        address = None if internal else (details.get("address") or None)
        return LedgerEvent(
            source="quidax", kind=Kind.FIAT_WITHDRAWAL if fiat else Kind.WITHDRAWAL,
            external_id=str(w["id"]), ts=ts, account_id=self._uid,
            base_asset=cur, base_qty=qty,
            quote_asset="NGN" if cur == "NGN" else None, quote_qty=qty if cur == "NGN" else None,
            fee_asset=cur if fee else None, fee_qty=fee if fee else None,
            status="completed",
            tx_hash=w.get("txId") or w.get("txid") or None, address=address,
            network=details.get("network") or ("internal" if internal else None),
            counterparty=(details.get("name") or None) if internal else None,
            payment_reference=w.get("reference") or None,
            raw=w,
        )

    # ------------------------------------------------------------------ instant swaps
    def _swaps(self) -> Iterator[LedgerEvent]:
        for s in self._paged(f"/users/{self._uid}/swap_transactions", [], "page"):
            yield self._swap_event(s)

    def _swap_event(self, s: dict) -> Optional[LedgerEvent]:
        frm = str(s.get("from_currency") or "").upper()
        to = str(s.get("to_currency") or "").upper()
        give = _dec(s.get("from_amount"))
        get = _dec(s.get("received_amount"))
        ts = _ts(s.get("created_at"))
        if not (frm and to and give and get and ts and s.get("id")):
            return None
        status = {"completed": "completed", "failed": "failed"}.get(str(s.get("status") or "").lower(), "pending")
        if status != "completed":
            return None  # unconfirmed / failed quotations never moved money
        if frm == "NGN":          # buying crypto with naira: NGN is the quote asset
            base, bq, quote, qq, side = to, get, frm, give, Side.BUY
            price = qq / bq
        else:                     # crypto -> NGN (or crypto -> crypto): sold the "from" asset
            base, bq, quote, qq, side = frm, give, to, get, Side.SELL
            price = _dec(s.get("execution_price")) or (qq / bq)
        return LedgerEvent(
            source="quidax", kind=Kind.CONVERT, external_id=str(s["id"]), ts=ts,
            account_id=self._uid, side=side,
            base_asset=base, base_qty=bq, quote_asset=quote, quote_qty=qq, price=price,
            status=status, raw=s,
        )


CONNECTOR = QuidaxConnector
