"""Remitano read-only connector (P2P trades only, partial).

Docs   https://developers.remitano.com (Swagger at https://api.remitano.com/api/v2/doc and
       https://api.remitano.com/api/v1/doc, read 2026-12-08)
Auth   NOT described on the developer site. The scheme below is taken from Remitano's own PHP client
       (github.com/remitano/remitano-php, src/Utils/ApiAuthHandler.php): an "APIAuth" HMAC-SHA1 header
         canonical = METHOD,content-type,content-md5,request-target,date     (comma separated)
         Authorization: APIAuth <api key>:<base64(HMAC-SHA1(secret, canonical))>
       with ``Content-Type: application/json``, ``Content-MD5`` = base64(md5(body)) (empty body for GET)
       and ``Date`` an RFC 7231 GMT date. Keys are created at https://remitano.com/settings/api_key.
Trades ``GET /api/v2/trades`` (v1 ``GET /trades`` is flagged deprecated "use v3"; no v3 spec exists).
       Filters: trade_status (paid|awaiting|unpaid|picked|active|closed|completed|disputed|
       closed_and_completed), trade_type (buy|sell), coin_currency, from_date, to_date.
       NO page/limit parameter is documented, so history is read in short date windows.
       Entity: ref, price, coin_currency, coin_amount, status, fiat_amount, created_at, currency.

What Remitano does NOT give us: counterparty, payment method, fee, completion time, and the buy/sell
side (only a ``trade_type`` filter). Side is inferred from which ``trade_type`` query returned the
trade; if a trade shows up under both, side is left empty rather than guessed.

Only GET is ever issued (there is no OAuth step). Nothing here can create, release, cancel, dispute or
mark a trade as paid, withdraw, or touch offers.
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import format_datetime
from typing import Any, Iterator, Optional
from urllib.parse import urlencode, urlsplit

from ..core.base import Connector
from ..core.errors import ApiError, UnsupportedError, ParseError
from ..core.http import HttpClient, HttpRequest, HttpResponse
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import hmac_b64

_WINDOW_DAYS = 7          # no paging documented: keep each call small
_MAX_WINDOWS = 2000
_DONE = {"completed", "released"}
_CANCELLED_WORDS = ("cancel", "expire", "closed")


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    if isinstance(v, float):  # only if a caller bypassed parse_float; go through repr, never binary
        return Decimal(repr(v))
    try:
        return Decimal(str(v).replace(",", "").strip())
    except InvalidOperation:
        raise ParseError(f"not a number: {str(v)[:40]!r}") from None


def _ts(v: Any) -> Optional[datetime]:
    if not v:
        return None
    s = str(v).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)   # NOT VERIFIED: docs do not state the zone of created_at
    return dt.astimezone(timezone.utc)


def map_status(raw: Any) -> str:
    s = str(raw or "").strip().lower()
    if s in _DONE:
        return "completed"
    if any(w in s for w in _CANCELLED_WORDS):
        return "cancelled"
    return "pending"          # includes 'disputed' and anything we do not recognise: never auto-complete


def http_date(clock_seconds: float) -> str:
    return format_datetime(datetime.fromtimestamp(clock_seconds, tz=timezone.utc), usegmt=True)


def content_md5(body: str) -> str:
    return base64.b64encode(hashlib.md5(body.encode()).digest()).decode()


def canonical_string(method: str, content_type: str, md5: str, target: str, date: str) -> str:
    return ",".join([method, content_type, md5, target, date])


class RemitanoConnector(Connector):
    info = SourceInfo(
        slug="remitano",
        name="Remitano",
        docs_url="https://developers.remitano.com",
        auth_fields=(
            AuthField("api_key", "API key", secret=False,
                      help="Remitano > Settings > API key (https://remitano.com/settings/api_key)."),
            AuthField("api_secret", "API secret", secret=True, help="Shown with the key; keep it private."),
        ),
        required_permissions=("None selectable that we could verify: the key page is behind a login. "
                              "If it offers permissions, tick read/view only and never withdraw or trade.",),
        supports=frozenset({Kind.P2P_ORDER}),
        p2p="partial",
        ip_whitelist="optional",
        history_limits=("No paging or history cap documented; read in 7-day windows. Only completed "
                        "trades are imported. No counterparty, payment method or fee is available."),
        region_notes="Remitano has Nigeria and Vietnam sites; NGN is a supported P2P fiat currency.",
        status="fixture_tested",
        category="p2p",
    )
    default_base_url = "https://api.remitano.com/api/v2"

    def __init__(self, credentials, http: Optional[HttpClient] = None, clock=None, base_url=None):
        kwargs = {} if clock is None else {"clock": clock}
        super().__init__(credentials, http or HttpClient(min_interval=0.5), base_url=base_url, **kwargs)

    # ------------------------------------------------------------------ http plumbing
    def _signed_get(self, path: str, params: Optional[list[tuple[str, str]]] = None) -> Any:
        query = urlencode(params or [])
        url = f"{self.base_url}{path}"
        target = urlsplit(url).path + (f"?{query}" if query else "")
        date = http_date(self.clock())
        md5 = content_md5("")
        sig = hmac_b64(self.credentials.get("api_secret", ""),
                       canonical_string("GET", "application/json", md5, target, date), "sha1")
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Content-MD5": md5,
            "Date": date,
            "Authorization": f"APIAuth {self.credentials.get('api_key', '')}:{sig}",
        }
        resp: HttpResponse = self.http.send(HttpRequest("GET", url, query=query, headers=headers))
        try:
            body = json.loads(resp.text, parse_float=Decimal) if resp.text else None
        except ValueError:
            body = None
        if resp.status >= 400:
            code = body.get("error") if isinstance(body, dict) else None
            raise ApiError(resp.status, code, (resp.text or "")[:200])
        return body

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        # Public Swagger document of the API; reachability only.
        host = urlsplit(self.base_url)
        resp = self.http.send(HttpRequest("GET", f"{host.scheme}://{host.netloc}/api/v2/doc",
                                          headers={"Accept": "application/json"}))
        return {"ok": resp.status < 400, "status": resp.status}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        today = datetime.fromtimestamp(self.clock(), tz=timezone.utc).strftime("%Y-%m-%d")
        body = self._signed_get("/trades", [("trade_status", "completed"), ("from_date", today)])
        if not isinstance(body, list):
            return VerifyResult(ok=False, message="Unexpected response from Remitano /trades (expected a list).")
        return VerifyResult(
            ok=True,
            permissions_found=["trade history (inferred: signed GET /trades answered)"],
            warnings=[
                "Remitano does not report what this key may do. If its settings page offers permissions, "
                "keep it to read/view only: never allow withdrawals or trading.",
                "Remitano's trade list has no counterparty, payment method or fee; those stay empty.",
            ],
            message="OK: signed read of /trades succeeded.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        if kind is not Kind.P2P_ORDER:
            raise UnsupportedError(f"remitano does not provide {kind.value}")
        recs: dict[str, dict] = {}
        sides: dict[str, set[str]] = {}
        for n, (w0, w1) in enumerate(iter_windows(since, until, _WINDOW_DAYS)):
            if n >= _MAX_WINDOWS:
                break
            for trade_type in ("buy", "sell"):
                body = self._signed_get("/trades", [
                    ("trade_status", "completed"), ("trade_type", trade_type),
                    ("from_date", _iso(w0)), ("to_date", _iso(w1)),
                ])
                for rec in body if isinstance(body, list) else []:
                    ref = str(rec["ref"])
                    recs[ref] = rec
                    sides.setdefault(ref, set()).add(trade_type)
        out = []
        for ref, rec in recs.items():
            seen = sides[ref]
            side = Side(next(iter(seen))) if len(seen) == 1 else None
            ev = self._normalise(rec, side)
            # We asked for trade_status=completed; still never trust the server to have filtered.
            if ev.status == "completed" and since <= ev.ts < until:
                out.append(ev)
        yield from sorted(out, key=lambda e: e.ts)

    # ------------------------------------------------------------------ normalisation
    def _normalise(self, rec: dict, side: Optional[Side]) -> LedgerEvent:
        ts = _ts(rec.get("created_at"))
        if ts is None:
            raise ApiError(200, None, f"Remitano trade {rec.get('ref')} has an unreadable created_at")
        return LedgerEvent(
            source="remitano",
            kind=Kind.P2P_ORDER,
            external_id=str(rec["ref"]),
            ts=ts,
            side=side,
            base_asset=(rec.get("coin_currency") or "").upper() or None,
            base_qty=_dec(rec.get("coin_amount")),
            quote_asset=(rec.get("currency") or "").upper() or None,
            quote_qty=_dec(rec.get("fiat_amount")),
            price=_dec(rec.get("price")),
            status=map_status(rec.get("status")),
            payment_reference=str(rec["ref"]),
            raw=json.loads(json.dumps(rec, default=str)),
        )


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


CONNECTOR = RemitanoConnector
