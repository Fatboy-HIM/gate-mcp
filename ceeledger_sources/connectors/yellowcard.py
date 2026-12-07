"""Yellow Card (Payments API / "B2B" business API) read-only connector.

Official docs: https://docs.yellowcard.engineering/  (Authentication: /docs/authentication-api,
Environments: /docs/environments-api, List Sends / List Receives / custody + conversion list endpoints
under /reference/*).

IMPORTANT SCOPE NOTE. Yellow Card's public API is a *business payment-rail* API, not a retail trading API.
A key belongs to a business ("partner") account created through the Yellow Card Treasury Portal. It can
read that partner's own history only:

  * Receives  (GET /business/receives/)      -> collected local fiat (e.g. NGN bank transfers in)
  * Sends     (GET /business/sends/)         -> local fiat payouts (e.g. NGN bank payouts)
  * Custody transactions (GET /business/transactions) -> stablecoin vault sends / receives
  * Conversions (GET /business/conversions)  -> USD balance <-> stablecoin conversions

Retail Yellow Card app trades (buy/sell by an individual user) are NOT available through this API and
must be imported from the app's statement export (csv_only for that part).

Authentication (YcHmacV1, docs /docs/authentication-api):
  X-YC-Timestamp: ISO-8601 time, within 5 minutes of server time
  Authorization : YcHmacV1 {apiKey}:{signature}
  signature     = base64( HMAC-SHA256( apiSecret, timestamp + path + METHOD [+ base64(sha256(body)) for POST/PUT] ) )
  ``path`` is the full request path including the ``/business`` prefix and EXCLUDING the query string.
This connector only issues GET requests, so no body hash is ever added.

Nothing here has been run against a live Yellow Card account (no keys were available); status is
``fixture_tested``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Mapping, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, SourceError, UnsupportedError
from ..core.http import HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import hmac_b64, iso_ms_z

PRODUCTION_URL = "https://api.yellowcard.io"
SANDBOX_URL = "https://sandbox.api.yellowcard.io"

_PAGE_SIZE = 100
_WINDOW_DAYS = 30           # our own conservative choice; the docs state no maximum date range
_MAX_PAGES = 10_000          # runaway guard

_COMPLETED = {"complete", "settlement_complete", "document_completed", "completed"}
_FAILED = {"failed", "expired", "denied", "rejected", "refund_failed", "settlement_failed"}
_CANCELLED = {"cancelled", "canceled", "refunded"}

_CHANNEL_LABELS = {"bank": "Bank Transfer", "eft": "Bank Transfer", "momo": "Mobile Money", "p2pmomo": "Mobile Money",
                   "p2p": "P2P", "card": "Card", "yellowCardPin": "Yellow Card PIN", "highvolumeotc": "OTC"}


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _ts(s: Any) -> datetime:
    if not s:
        raise SourceError("record without a timestamp")
    txt = str(s).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(txt)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _iso_ms(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _status(raw: Any) -> str:
    s = str(raw or "").strip().lower()
    if s in _COMPLETED:
        return "completed"
    if s in _FAILED:
        return "failed"
    if s in _CANCELLED:
        return "cancelled"
    return "pending"          # Yellow Card: treat any unrecognised status as in progress


def _first(*vals: Any) -> Optional[str]:
    for v in vals:
        if v not in (None, ""):
            return str(v)
    return None


def _sum_fees(rec: Mapping[str, Any]) -> Optional[Decimal]:
    parts = [_dec(rec.get(k)) for k in ("serviceFeeAmountUSD", "networkFeeAmountUSD", "partnerFeeAmountUSD")]
    parts = [p for p in parts if p is not None]
    return sum(parts, Decimal(0)) if parts else None


class YellowCardConnector(Connector):
    info = SourceInfo(
        slug="yellowcard",
        name="Yellow Card (business Payments API)",
        docs_url="https://docs.yellowcard.engineering/",
        auth_fields=(
            AuthField("api_key", "API key", secret=False,
                      help="Treasury Portal > API Keys > Create New. Create a key with API read permission only."),
            AuthField("api_secret", "API secret", secret=True,
                      help="Shown once when the key is created. Used locally to sign requests; never sent."),
            AuthField("environment", "Environment (production or sandbox)", required=False,
                      help="Leave empty for production. Use 'sandbox' only with sandbox keys."),
        ),
        required_permissions=("API read",),
        supports=frozenset({Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL, Kind.DEPOSIT, Kind.WITHDRAWAL,
                            Kind.CONVERT, Kind.TRANSFER}),
        p2p="none",
        ip_whitelist="required",
        history_limits=("Business account only. Receives/sends are listed by date window (default 24h if no dates; "
                       "this connector pages 30-day windows). Retail Yellow Card app trades are not exposed: "
                       "use the app statement export (csv_only). No retention limit is documented."),
        region_notes="Whitelist both IPv4 and IPv6 egress addresses in the Treasury Portal; sandbox keys do not work on production.",
        status="fixture_tested",
        category="ramp",
    )
    default_base_url = PRODUCTION_URL

    def __init__(self, credentials, http=None, clock=None, base_url=None):  # type: ignore[no-untyped-def]
        import time

        creds = dict(credentials)
        if base_url is None and str(creds.get("environment", "")).strip().lower() == "sandbox":
            base_url = SANDBOX_URL
        super().__init__(creds, http=http, clock=clock or time.time, base_url=base_url)

    # ------------------------------------------------------------------ signing / transport
    def _auth_headers(self, path: str, method: str = "GET") -> dict[str, str]:
        """Build X-YC-Timestamp + Authorization exactly as docs /docs/authentication-api describe."""
        timestamp = iso_ms_z(self.clock())
        message = timestamp + path + method.upper()      # GET: no body hash is appended
        signature = hmac_b64(self.credentials["api_secret"], message)
        return {
            "X-YC-Timestamp": timestamp,
            "Authorization": f"YcHmacV1 {self.credentials['api_key']}:{signature}",
            "Accept": "application/json",
        }

    def _get(self, path: str, params: Optional[Mapping[str, Any]] = None, signed: bool = True) -> Any:
        """Single read-only GET. ``path`` includes the /business prefix and is signed WITHOUT the query."""
        headers = self._auth_headers(path, "GET") if signed else {"Accept": "application/json"}
        query = urlencode([(k, v) for k, v in (params or {}).items() if v is not None])
        req = HttpRequest("GET", f"{self.base_url}{path}", query, headers)
        resp = self.http.send(req)
        data: Any = None
        if resp.text:
            try:
                # parse_float=str keeps decimal text exact (no binary float rounding)
                data = json.loads(resp.text, parse_float=str)
            except ValueError:
                data = None
        if resp.status >= 400:
            code = data.get("code") if isinstance(data, dict) else None
            msg = data.get("message") if isinstance(data, dict) else resp.text[:300]
            raise ApiError(resp.status, code, str(msg))
        return data

    # ------------------------------------------------------------------ required API
    def ping(self) -> dict:
        """Reachability only. Yellow Card documents no public status endpoint; ``GET /business/rates`` is
        shown in the docs without credentials. A generic 401 AuthenticationError also proves the API is up."""
        try:
            self._get("/business/rates", signed=False)
            return {"ok": True, "base_url": self.base_url, "note": "reachable"}
        except AuthError as e:
            if "AuthenticationError" in str(e) or "invalid apiKey" in str(e):
                return {"ok": True, "base_url": self.base_url, "note": "reachable (endpoint requires signature)"}
            raise
        except ApiError as e:
            if e.code == "AuthenticationError":
                return {"ok": True, "base_url": self.base_url, "note": "reachable (endpoint requires signature)"}
            raise

    def verify(self) -> VerifyResult:
        self.require_credentials()
        data = self._get("/business/account")            # GET /business/account: partner balances (read)
        accounts = data.get("accounts", []) if isinstance(data, dict) else []
        currencies = sorted({str(a.get("currency")) for a in accounts if isinstance(a, dict) and a.get("currency")})
        env = "sandbox" if self.base_url == SANDBOX_URL else "production"
        return VerifyResult(
            ok=True,
            account_label=f"Yellow Card business account ({env}); balances: {', '.join(currencies) or 'none'}",
            permissions_found=["API read (balances endpoint answered)"],
            risky_permissions=[],
            warnings=[
                "Yellow Card does not report a key's permissions over the API, so write access cannot be detected. "
                "In the Treasury Portal confirm this key has API read only (no API write)."
            ],
            message="Authenticated read-only call succeeded.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.FIAT_DEPOSIT:
            yield from self._fetch_windowed("/business/receives/", "collections", since, until, self._norm_receive)
        elif kind == Kind.FIAT_WITHDRAWAL:
            yield from self._fetch_windowed("/business/sends/", "payments", since, until, self._norm_send)
        elif kind in (Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.TRANSFER):
            yield from self._fetch_custody(kind, since, until)
        elif kind == Kind.CONVERT:
            yield from self._fetch_conversions(since, until)
        else:
            raise UnsupportedError(f"yellowcard does not provide {kind.value}")

    # ------------------------------------------------------------------ list endpoints
    def _fetch_windowed(self, path, list_key, since, until, norm) -> Iterator[LedgerEvent]:  # type: ignore[no-untyped-def]
        """Sends/receives: startDate AND endDate must both be sent (otherwise the API defaults to the last 24h).
        Paging uses perPage/startAt; sorted ascending by createdAt so results are oldest-first."""
        for w_start, w_end in iter_windows(since, until, _WINDOW_DAYS):
            seen: set[str] = set()
            offset = 0
            for _ in range(_MAX_PAGES):
                params = {
                    "startDate": _iso_ms(w_start), "endDate": _iso_ms(w_end),
                    "rangeBy": "createdAt", "sortBy": "createdAt", "orderBy": "asc",
                    "perPage": _PAGE_SIZE,
                }
                if offset:
                    params["startAt"] = offset
                data = self._get(path, params)
                items = data.get(list_key, []) if isinstance(data, dict) else (data or [])
                new = 0
                for rec in items:
                    rid = str(rec.get("id"))
                    if rid in seen:
                        continue
                    seen.add(rid)
                    new += 1
                    ev = norm(rec)
                    if since <= ev.ts < until:
                        yield ev
                # short page or nothing new => last page (dedupe also guards an off-by-one in startAt semantics)
                if len(items) < _PAGE_SIZE or new == 0:
                    break
                offset += len(items)

    def _fetch_cursor(self, path, list_key, params, next_key_path) -> Iterator[dict]:  # type: ignore[no-untyped-def]
        cursor = None
        for _ in range(_MAX_PAGES):
            q = dict(params)
            if cursor:
                q["cursor"] = cursor
            data = self._get(path, q)
            if not isinstance(data, dict):
                return
            for rec in data.get(list_key, []):
                yield rec
            cursor = next_key_path(data)
            if not cursor:
                return

    def _fetch_custody(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # DEPOSIT / WITHDRAWAL / TRANSFER share one endpoint: fetch it once per (since, until) and split locally.
        key = (since, until)
        cache = getattr(self, "_custody_cache", None)
        if cache is None or cache[0] != key:
            cache = (key, list(self._fetch_custody_all(since, until)))
            self._custody_cache = cache
        yield from (e for e in cache[1] if e.kind == kind)

    def _fetch_custody_all(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        params = {"startDate": since.astimezone(timezone.utc).date().isoformat(),
                  "endDate": until.astimezone(timezone.utc).date().isoformat(), "pageSize": _PAGE_SIZE}
        recs = self._fetch_cursor("/business/transactions", "transactions", params,
                                  lambda d: (d.get("pagination") or {}).get("nextCursor"))
        seen: set[str] = set()
        out = []
        for rec in recs:
            rid = str(rec.get("id"))
            if rid in seen:
                continue
            seen.add(rid)
            ev = self._norm_custody(rec)
            if since <= ev.ts < until:
                out.append(ev)
        out.sort(key=lambda e: e.ts)
        yield from out

    def _fetch_conversions(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        params = {"dateFrom": _iso_ms(since), "dateTo": _iso_ms(until), "limit": _PAGE_SIZE}
        recs = self._fetch_cursor("/business/conversions", "conversions", params,
                                  lambda d: d.get("nextCursor") if d.get("hasMore", True) else None)
        seen: set[str] = set()
        out = []
        for rec in recs:
            rid = str(rec.get("id"))
            if rid in seen:
                continue
            seen.add(rid)
            ev = self._norm_conversion(rec)
            if since <= ev.ts < until:
                out.append(ev)
        out.sort(key=lambda e: e.ts)
        yield from out

    # ------------------------------------------------------------------ normalisers
    def _norm_receive(self, r: dict) -> LedgerEvent:
        """A Receive = the business collected local fiat from a payer (NGN into the business). USD is the API
        base currency (``amount``); ``convertedAmount`` is the local-currency amount at ``rate`` (local per USD)."""
        src = r.get("source") or {}
        recip = r.get("recipient") or {}
        bank = r.get("bankInfo") or {}
        ccy = str(r.get("currency") or "").upper() or None
        return LedgerEvent(
            source="yellowcard", kind=Kind.FIAT_DEPOSIT, external_id=str(r["id"]), ts=_ts(r.get("createdAt")),
            account_id=_first(r.get("fiatWallet")) or "main",
            base_asset=ccy, base_qty=_dec(r.get("convertedAmount")),
            quote_asset="USD", quote_qty=_dec(r.get("amount")),
            fee_asset="USD" if _sum_fees(r) is not None else None, fee_qty=_sum_fees(r),
            status=_status(r.get("status")),
            counterparty=_first(src.get("accountName"), recip.get("name"), recip.get("businessName")),
            payment_method=self._method(r, src),
            # `reference` is the code the payer must put in the bank transfer narration (docs: List Receive).
            payment_reference=_first(r.get("reference"), r.get("sequenceId")),
            address=_first(bank.get("accountNumber")),
            raw=r,
        )

    def _norm_send(self, r: dict) -> LedgerEvent:
        """A Send = the business paid out local fiat (e.g. NGN to a bank account) from its USD balance."""
        dest = r.get("destination") or {}
        ccy = str(r.get("currency") or "").upper() or None
        return LedgerEvent(
            source="yellowcard", kind=Kind.FIAT_WITHDRAWAL, external_id=str(r["id"]), ts=_ts(r.get("createdAt")),
            account_id=_first(r.get("fiatWallet")) or "main",
            base_asset=ccy, base_qty=_dec(r.get("convertedAmount")),
            quote_asset="USD", quote_qty=_dec(r.get("amount")),
            fee_asset="USD" if _sum_fees(r) is not None else None, fee_qty=_sum_fees(r),
            status=_status(r.get("status")),
            counterparty=_first(dest.get("accountName"), dest.get("businessName"),
                                " ".join(x for x in (dest.get("firstName"), dest.get("lastName")) if x) or None),
            payment_method=self._method(r, dest),
            # memo (narration set by the partner) -> sessionId (provider/NIBSS settlement session) -> sequenceId
            payment_reference=_first(dest.get("memo"), r.get("sessionId"), r.get("sequenceId")),
            address=_first(dest.get("accountNumber")),
            raw=r,
        )

    @staticmethod
    def _method(r: dict, party: dict) -> Optional[str]:
        label = _CHANNEL_LABELS.get(str(r.get("channelType") or ""), r.get("channelType"))
        bank = _first(party.get("networkName"), party.get("bankName"), party.get("accountBank"))
        if label and bank:
            return f"{label} ({bank})"
        return label or bank

    def _norm_custody(self, r: dict) -> LedgerEvent:
        is_send = str(r.get("type")).lower() == "send"
        if str(r.get("destinationType") or "").upper() == "INTERNAL":
            kind = Kind.TRANSFER
        else:
            kind = Kind.WITHDRAWAL if is_send else Kind.DEPOSIT
        return LedgerEvent(
            source="yellowcard", kind=kind, external_id=str(r["id"]), ts=_ts(r.get("createdAt")),
            account_id=_first(r.get("sourceVaultId") if is_send else r.get("destinationVaultId")) or "main",
            base_asset=_first(r.get("currency")), base_qty=_dec(r.get("amount")),
            status=_status(r.get("status")),
            payment_reference=_first(r.get("sequenceId")),
            tx_hash=_first(r.get("transactionHash")),
            address=_first(r.get("destinationAddress") if is_send else r.get("sourceAddress")),
            network=_first(r.get("network")),
            raw=r,
        )

    def _norm_conversion(self, r: dict) -> LedgerEvent:
        src, dst = str(r.get("sourceCurrency") or "").upper(), str(r.get("destinationCurrency") or "").upper()
        s_amt, d_amt = _dec(r.get("sourceAmount")), _dec(r.get("destinationAmount"))
        ttype = str(r.get("transferType") or "").lower()
        if ttype == "crypto-fiat":      # sold the crypto (source) for fiat/USD (destination)
            side, base, bqty, quote, qqty = Side.SELL, src, s_amt, dst, d_amt
        else:                           # fiat-crypto (or unknown): bought the destination with the source
            side = Side.BUY if ttype == "fiat-crypto" else None
            base, bqty, quote, qqty = dst, d_amt, src, s_amt
        return LedgerEvent(
            source="yellowcard", kind=Kind.CONVERT, external_id=str(r["id"]), ts=_ts(r.get("createdAt")),
            side=side, base_asset=base or None, base_qty=bqty, quote_asset=quote or None, quote_qty=qqty,
            status=_status(r.get("status")),
            payment_reference=_first(r.get("idempotencyKey")),
            raw=r,
        )


CONNECTOR = YellowCardConnector
