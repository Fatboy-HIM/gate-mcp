"""Busha (Nigeria crypto <-> naira) read-only connector.

Docs: https://docs.busha.io  (guides + API reference + OpenAPI spec bushaHQ/openapi, read 2026-12).
Base URL  https://api.busha.io (production), https://api.sandbox.busha.so (sandbox). The OpenAPI
          ``servers`` block says ``.io``; the "first request" guide still says ``api.busha.co``. Override
          with ``base_url`` if one of them does not answer for you.
Auth      ``Authorization: Bearer <secret key>``. The dashboard shows the key once; it is a base64 blob of
          the key pair and is used as-is. Optional ``X-BU-PROFILE-ID`` acts on behalf of a customer profile.
Scopes    Read endpoints list ``api:read`` or a specific scope (``transactions:read``, ``transfers:read``,
          ``balances:read``, ``exchange:read``) in the OpenAPI ``security`` block.
Limits    100 requests/minute unless an ``x-rate-limit`` header says otherwise; 429 beyond that.
Paging    ``cursor`` + ``limit``; response ``pagination.next_cursor`` is absent on the last page.

IMPORTANT - who this is for: the Busha API belongs to *Busha Business* (KYB-verified business account,
Settings > Developer tools > API Tokens). A personal-only Busha user has no documented way to create
a secret key; their history stays CSV / statement only.

Only GET requests are ever issued. Nothing here creates quotes, transfers, orders or recipients.

Mapping
  GET /v1/transfers           quote-based buys / sells / conversions -> Kind.CONVERT
                              (crypto leg = base, fiat leg = quote, side from category; bank payout
                              narration / NIBSS session id / quote reference -> payment_reference)
  GET /v1/transactions        deposits/receives      -> DEPOSIT or FIAT_DEPOSIT
                              withdrawals/sends      -> WITHDRAWAL or FIAT_WITHDRAWAL
                              rewards, savings.interests -> REWARD
                              savings, savings.deposit, savings.withdrawals -> TRANSFER
                              (buys/sells/converts rows are NOT imported: they are the ledger side of the
                              transfers above and would double count. utilities, loans, card_fees, perps
                              are not imported.)
  GET /v1/exchange/fills      order-book executions -> Kind.TRADE
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, UnsupportedError, ParseError
from ..core.http import HttpClient, HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult

SANDBOX_URL = "https://api.sandbox.busha.so"
_FIAT = {"NGN", "GHS", "KES", "USD", "ZAR", "EUR", "GBP"}
_LIMIT = 100          # tx/transfers: default unknown, max not documented (NOT VERIFIED)
_FILL_LIMIT = 200     # documented cap for fills
_MAX_PAGES = 5000

_TRANSFER_STATUS = {
    "pending": "pending", "processing": "pending",
    "cancelled": "cancelled",
    "funds_not_delivered": "failed", "funds_refunded": "failed", "reverse_fund_conversion": "failed",
    "funds_converted": "completed", "funds_received": "completed",
    "outgoing_payment_sent": "completed", "funds_delivered": "completed", "completed": "completed",
}
_TX_STATUS = {"completed": "completed", "pending": "pending", "pending_review": "pending",
              "processing": "pending", "failed": "failed", "cancelled": "cancelled"}

# transaction type -> (fiat kind, crypto kind)
_TX_KINDS: dict[str, tuple[Kind, Kind]] = {
    "deposits": (Kind.FIAT_DEPOSIT, Kind.DEPOSIT),
    "receives": (Kind.FIAT_DEPOSIT, Kind.DEPOSIT),
    "withdrawals": (Kind.FIAT_WITHDRAWAL, Kind.WITHDRAWAL),
    "sends": (Kind.FIAT_WITHDRAWAL, Kind.WITHDRAWAL),
    "rewards": (Kind.REWARD, Kind.REWARD),
    "savings.interests": (Kind.REWARD, Kind.REWARD),
    "savings": (Kind.TRANSFER, Kind.TRANSFER),
    "savings.deposit": (Kind.TRANSFER, Kind.TRANSFER),
    "savings.withdrawals": (Kind.TRANSFER, Kind.TRANSFER),
}


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    if isinstance(v, Decimal):
        return v
    if isinstance(v, float):
        return Decimal(repr(v))
    try:
        return Decimal(str(v).replace(",", "").strip())
    except InvalidOperation:
        raise ParseError(f"not a number: {str(v)[:40]!r}") from None


def _abs(v: Optional[Decimal]) -> Optional[Decimal]:
    return abs(v) if v is not None else None


def _ts(v: Any) -> Optional[datetime]:
    if not v:
        return None
    s = str(v).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


def _is_fiat(code: Optional[str]) -> bool:
    return (code or "").upper() in _FIAT


class BushaConnector(Connector):
    info = SourceInfo(
        slug="busha",
        name="Busha (Business API)",
        docs_url="https://docs.busha.io/api-reference/introduction",
        auth_fields=(
            AuthField("api_key", "Secret API key", secret=True,
                      help="Busha Business dashboard > Settings > Developer tools > API Tokens > Add New Token. "
                           "Sent as 'Authorization: Bearer <key>'. Shown once."),
            AuthField("profile_id", "Profile ID (optional)", secret=False, required=False,
                      help="Only for acting on a customer profile (X-BU-PROFILE-ID). Leave empty for your own business."),
            AuthField("environment", "Environment (optional)", secret=False, required=False,
                      help="'production' (default) or 'sandbox' (api.sandbox.busha.so)."),
        ),
        required_permissions=("api:read  (or transactions:read + transfers:read + balances:read + exchange:read)",),
        supports=frozenset({Kind.CONVERT, Kind.DEPOSIT, Kind.FIAT_DEPOSIT, Kind.WITHDRAWAL,
                            Kind.FIAT_WITHDRAWAL, Kind.REWARD, Kind.TRANSFER, Kind.TRADE}),
        p2p="none",
        ip_whitelist="optional",
        history_limits=("Busha Business accounts only (KYB needed for live keys); personal-app history is CSV only. "
                        "No history cap is documented; transfers and transactions are read by UTC date range. "
                        "Bills, airtime, vouchers, cards, loans, perps and the ledger rows for buys/sells/converts "
                        "(already covered by transfers) are not imported."),
        region_notes="NGN, GHS and KES fiat balances; crypto and stablecoins.",
        status="fixture_tested",
        category="ramp",
    )
    default_base_url = "https://api.busha.io"
    extra_allowed_hosts = ('api.sandbox.busha.so',)

    def __init__(self, credentials, http: Optional[HttpClient] = None, clock=None, base_url=None):
        kwargs = {} if clock is None else {"clock": clock}
        if base_url is None and (credentials.get("environment") or "").strip().lower() == "sandbox":
            base_url = SANDBOX_URL
        # 100 req/min default limit -> 0.7s spacing keeps a long sync under it.
        super().__init__(credentials, http or HttpClient(min_interval=0.7), base_url=base_url, **kwargs)

    # ------------------------------------------------------------------ http plumbing
    def _headers(self, auth: bool = True) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if auth:
            h["Authorization"] = f"Bearer {self.credentials.get('api_key', '')}"
            pid = (self.credentials.get("profile_id") or "").strip()
            if pid:
                h["X-BU-PROFILE-ID"] = pid
        return h

    def _get(self, path: str, params: Optional[list[tuple[str, str]]] = None, auth: bool = True) -> dict:
        req = HttpRequest(method="GET", url=f"{self.base_url}{path}",
                          query=urlencode(params or []), headers=self._headers(auth))
        resp = self.http.send(req)
        try:
            body = resp.json()
        except ValueError:
            body = None
        err = body.get("error") if isinstance(body, dict) else None
        if resp.status >= 400 or (isinstance(body, dict) and body.get("status") == "error") or err:
            name = err.get("name") if isinstance(err, dict) else None
            msg = (err.get("message") if isinstance(err, dict) else None) or \
                  (body.get("message") if isinstance(body, dict) else None) or resp.text[:200]
            raise ApiError(resp.status, name, str(msg))
        return body if isinstance(body, dict) else {}

    def _paged(self, path: str, params: list[tuple[str, str]], limit: int) -> Iterator[dict]:
        cursor = ""
        seen: set[str] = set()
        for _ in range(_MAX_PAGES):
            q = list(params) + [("limit", str(limit))]
            if cursor:
                q.append(("cursor", cursor))
            body = self._get(path, q)
            rows = body.get("data") or []
            if not isinstance(rows, list):
                return
            yield from rows
            cursor = str((body.get("pagination") or {}).get("next_cursor") or "")
            if not cursor or not rows or cursor in seen:
                return
            seen.add(cursor)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        try:
            self._get("/health", auth=False)
            return {"ok": True, "authenticated": False, "base_url": self.base_url}
        except AuthError:
            return {"ok": True, "authenticated": False, "note": "host reachable; endpoint wants a key"}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        try:
            body = self._get("/v1/balances")
        except AuthError as e:
            return VerifyResult(ok=False, message=f"Busha rejected the key: {e}")
        except ApiError as e:
            return VerifyResult(ok=False, message=str(e))
        rows = body.get("data") or []
        label = ""
        if rows and isinstance(rows[0], dict):
            label = str(rows[0].get("profile_id") or rows[0].get("user_id") or "")
        return VerifyResult(
            ok=True,
            account_label=label,
            permissions_found=["balances:read (or api:read)"],
            risky_permissions=[],   # the API never reports a token's scopes, so none can be "found"
            warnings=[
                "Busha does not expose a token's scopes, so CeeLedger cannot prove this key is read-only. "
                "Busha's quick start says a default token has 'full permissions' (create transfers, payouts, "
                "recipients). In the token form tick only the read permissions (api:read). CeeLedger only ever "
                "sends GET requests.",
                "Import covers transfers, transactions and exchange fills; each needs its own read scope, so a "
                "narrow token may show per-kind 401 errors during sync.",
            ] + (["Environment is 'sandbox': test data only."] if self.base_url == SANDBOX_URL else []),
            message="Busha key accepted (GET /v1/balances).",
        )

    # ------------------------------------------------------------------ fetch
    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.CONVERT:
            events = self._transfers(since, until)
        elif kind == Kind.TRADE:
            events = self._fills(since, until)
        elif kind in (Kind.DEPOSIT, Kind.FIAT_DEPOSIT, Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL,
                      Kind.REWARD, Kind.TRANSFER):
            events = self._transactions(kind, since, until)
        else:
            raise UnsupportedError(f"busha does not provide {kind.value}")
        out = [e for e in events if since <= e.ts < until]
        out.sort(key=lambda e: e.ts)
        yield from out

    def _date_params(self, since: datetime, until: datetime) -> list[tuple[str, str]]:
        # start/end are inclusive UTC calendar dates; exact filtering happens locally.
        return [("start_date", _day(since)), ("end_date", _day(until - timedelta(microseconds=1))),
                ("sort", "asc")]

    # ---- transfers -> CONVERT
    def _transfers(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for r in self._paged("/v1/transfers", self._date_params(since, until), _LIMIT):
            ev = self._transfer_event(r)
            if ev is not None:
                yield ev

    @staticmethod
    def _converts(r: dict) -> bool:
        stages = r.get("stages")
        if isinstance(stages, list) and stages:
            return "conversion" in stages
        src, tgt = str(r.get("source_currency") or "").upper(), str(r.get("target_currency") or "").upper()
        return bool(src and tgt and src != tgt)

    def _transfer_event(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ts(r.get("created_at"))
        if ts is None or not r.get("id") or not self._converts(r):
            return None
        src, tgt = str(r.get("source_currency") or "").upper(), str(r.get("target_currency") or "").upper()
        sa, ta = _abs(_dec(r.get("source_amount"))), _abs(_dec(r.get("target_amount")))
        if _is_fiat(tgt) and not _is_fiat(src):                # crypto -> fiat: sell
            base, bq, quote, qq, side = src, sa, tgt, ta, Side.SELL
        elif _is_fiat(src) and not _is_fiat(tgt):              # fiat -> crypto: buy
            base, bq, quote, qq, side = tgt, ta, src, sa, Side.BUY
        else:                                                  # crypto<->crypto or fiat<->fiat: received leg is "base"
            base, bq, quote, qq, side = tgt, ta, src, sa, Side.BUY
        price = (qq / bq) if (bq and qq is not None and bq != 0) else None

        fees = [f for f in (r.get("fees") or []) if isinstance(f, dict)]
        fee_asset = fee_qty = None
        if fees:
            fee_asset = ((fees[0].get("amount") or {}).get("currency") or "").upper() or None
            total = Decimal(0)
            for f in fees:
                a = f.get("amount") or {}
                if (a.get("currency") or "").upper() == fee_asset and _dec(a.get("amount")) is not None:
                    total += _dec(a.get("amount"))
            fee_qty = total

        pay_out, pay_in = r.get("pay_out") or {}, r.get("pay_in") or {}
        leg = next((p for p in (pay_out, pay_in) if p.get("type") in ("bank_transfer", "mobile_money")), {})
        det = leg.get("recipient_details") or {}
        method = None
        if leg.get("type") == "bank_transfer":
            method = f"Bank Transfer ({det['bank_name']})" if det.get("bank_name") else "Bank Transfer"
        elif leg.get("type") == "mobile_money":
            method = f"Mobile Money ({det['provider']})" if det.get("provider") else "Mobile Money"
        # Bank-matching key: what the bank statement can show. Narration > NIBSS session id > quote reference.
        ref = (pay_out.get("narration") or leg.get("narration") or leg.get("session_id")
               or pay_out.get("session_id") or r.get("reference") or None)
        crypto_leg = next((p for p in (pay_out, pay_in) if p.get("type") == "address"), {})
        return LedgerEvent(
            source="busha", kind=Kind.CONVERT, external_id=str(r["id"]), ts=ts,
            side=side, base_asset=base, base_qty=bq, quote_asset=quote, quote_qty=qq, price=price,
            fee_asset=fee_asset, fee_qty=fee_qty,
            status=_TRANSFER_STATUS.get(str(r.get("status") or "").lower(), "pending"),
            counterparty=det.get("account_name") or det.get("name") or None,
            payment_method=method, payment_reference=str(ref) if ref else None,
            tx_hash=crypto_leg.get("blockchain_hash") or None,
            address=crypto_leg.get("address") or None,
            network=crypto_leg.get("network") or None,
            raw=r,
        )

    # ---- transactions -> deposits / withdrawals / rewards / transfers
    def _transactions(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        types = sorted(t for t, ks in _TX_KINDS.items() if kind in ks)
        params = self._date_params(since, until) + [("type", ",".join(types))]
        for r in self._paged("/v1/transactions", params, _LIMIT):
            tmap = _TX_KINDS.get(str(r.get("type") or ""))
            if not tmap:
                continue
            fiat = bool(r.get("is_fiat"))
            if tmap[0 if fiat else 1] != kind:
                continue
            ev = self._tx_event(r, kind)
            if ev is not None:
                yield ev

    def _tx_event(self, r: dict, kind: Kind) -> Optional[LedgerEvent]:
        ts = _ts(r.get("created_at"))
        if ts is None or not r.get("id"):
            return None
        meta = r.get("meta") or {}
        incoming = kind in (Kind.DEPOSIT, Kind.FIAT_DEPOSIT) or (kind == Kind.REWARD)
        party = (meta.get("source") if incoming else meta.get("destination")) or {}
        other = (meta.get("destination") if incoming else meta.get("source")) or {}
        party = party or other
        ptype = party.get("type")
        name = party.get("account_name")
        if not name and (party.get("first_name") or party.get("last_name")):
            name = f"{party.get('first_name', '')} {party.get('last_name', '')}".strip()
        name = name or party.get("username") or party.get("email") or None
        method = None
        if ptype == "bank_transfer":
            method = f"Bank Transfer ({party['bank_name']})" if party.get("bank_name") else "Bank Transfer"
        elif ptype == "wire_transfer":
            method = "Wire Transfer"
        elif ptype == "mobile_money":
            method = f"Mobile Money ({party['provider']})" if party.get("provider") else "Mobile Money"
        elif ptype in ("username", "email"):
            method = "Busha transfer"
        fee = meta.get("fee") or {}
        fee_qty = _dec(fee.get("amount"))
        ref = party.get("session_id") or r.get("reference") or None
        return LedgerEvent(
            source="busha", kind=kind, external_id=str(r["id"]), ts=ts,
            base_asset=str(r.get("currency") or "").upper() or None, base_qty=_abs(_dec(r.get("amount"))),
            fee_asset=(str(fee.get("currency") or "").upper() or None) if fee_qty is not None else None,
            fee_qty=fee_qty,
            status=_TX_STATUS.get(str(r.get("status") or "").lower(), "pending"),
            counterparty=name, payment_method=method, payment_reference=str(ref) if ref else None,
            tx_hash=party.get("hash") or None,
            address=party.get("address") or None,
            network=party.get("network_name") or None,
            raw=r,
        )

    # ---- exchange fills -> TRADE
    def _fills(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        params = [("from", _iso(since)), ("to", _iso(until))]
        for r in self._paged("/v1/exchange/fills", params, _FILL_LIMIT):
            ts = _ts(r.get("time"))
            market = str(r.get("market") or "")
            if ts is None or not r.get("fill_id") or "-" not in market:
                continue
            base, quote = market.upper().split("-", 1)
            side = Side.BUY if str(r.get("side")).lower() == "buy" else Side.SELL
            yield LedgerEvent(
                source="busha", kind=Kind.TRADE, external_id=str(r["fill_id"]), ts=ts,
                side=side, base_asset=base, base_qty=_abs(_dec(r.get("quantity"))),
                quote_asset=quote, quote_qty=_abs(_dec(r.get("quote_quantity"))), price=_dec(r.get("price")),
                fee_asset=(str(r.get("fee_currency") or "").upper() or None) if r.get("fee") is not None else None,
                fee_qty=_dec(r.get("fee")),
                status="completed",
                payment_reference=str(r["order_id"]) if r.get("order_id") else None,
                raw=r,
            )


CONNECTOR = BushaConnector
