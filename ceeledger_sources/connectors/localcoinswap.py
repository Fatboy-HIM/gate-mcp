"""LocalCoinSwap (non-custodial P2P marketplace) read-only connector.

Docs   https://localcoinswap.com/developers  (OpenAPI 3.1 at https://localcoinswap.com/openapi.json,
       Markdown copy at https://localcoinswap.com/llms-full.txt; read 2026-12-08)
Base   https://api.localcoinswap.com
Auth   ``Authorization: ApiKey lcs_<prefix>_<secret>``. Keys carry scopes: ``read`` (GET outside the
       wallet endpoints, every key has it), ``trade`` (writes) and ``wallet`` (sign/broadcast).
Limit  60 requests/minute per account across all keys; HTTP 429 + ``Retry-After`` (the shared
       HttpClient honours it).
Paging ``GET /api/v2/trades/list/`` takes ``limit`` / ``offset`` and answers
       ``{count, next, previous, offset, limit, total_pages, results: [...]}``.

Only GET is ever issued. No OAuth step exists, so there is no non-GET call at all: nothing here can
start, accept, cancel, dispute or release a trade, chat, or touch a wallet. The wallet endpoints are
never called, so a key with only the ``read`` scope is enough (and is what the guide asks for).

Mapping (Kind.P2P_ORDER)
  uuid                        -> external_id and payment_reference (LocalCoinSwap shows no bank narration)
  buyer / seller usernames    -> side (compared with the ``username`` credential) and counterparty
  coin_amount / coin_currency -> base_qty / base_asset
  fiat_amount / fiat_currency -> quote_qty / quote_asset
  price                       -> DERIVED fiat_amount / coin_amount (the list has no price field)
  offer.payment_method.name   -> payment_method
  time_created (epoch s)      -> ts. NOTE: the list has no completion time; the CSV download endpoint
                                 does, but it is not used here.
  fee                         -> not provided by the list endpoint, left empty.
"""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, SourceError, UnsupportedError
from ..core.http import HttpClient, HttpRequest, HttpResponse
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.signing import from_s

_PAGE = 50
_MAX_PAGES = 5000  # runaway-loop guard

# Documented trade statuses (GET /api/v2/trades/list/ "status" enum), grouped for the ledger.
_COMPLETED = {"COMPLETED", "DISPUTE_RESOLVE_BUYER"}   # crypto ended up with the buyer
_CANCELLED = {"CANCELLED", "CANCELLED_AFTER_ESCROW", "EXPIRED", "REJECTED", "DISPUTE_RESOLVE_SELLER",
              "CANCELLATION_REJECTED"}
_FAILED = {"BROADCASTING_ESCROW_FAILED", "CRYPTO_ESC_FAILED", "BROADCASTING_RELEASE_FAILED", "CRYPTO_REL_FAILED"}


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def map_status(raw: Any) -> str:
    s = str(raw or "").upper()
    if s in _COMPLETED:
        return "completed"
    if s in _CANCELLED:
        return "cancelled"
    if s in _FAILED:
        return "failed"
    return "pending"


class LocalCoinSwapConnector(Connector):
    info = SourceInfo(
        slug="localcoinswap",
        name="LocalCoinSwap",
        docs_url="https://localcoinswap.com/developers",
        auth_fields=(
            AuthField("api_key", "API key", secret=True,
                      help="LocalCoinSwap > Preferences > API. Create a key with the READ scope only. "
                           "Looks like lcs_<prefix>_<secret>; shown once."),
            AuthField("username", "Your LocalCoinSwap username", secret=False,
                      help="Needed to tell your buys from your sells: the trade list names the buyer and "
                           "the seller but not which one is you."),
            AuthField("include_cancelled", "Also import cancelled/expired trades (optional)", secret=False,
                      required=False, help="Enter 1 to import them with status 'cancelled'. Default: skipped."),
        ),
        required_permissions=("read scope only (do NOT tick trade or wallet)",),
        supports=frozenset({Kind.P2P_ORDER}),
        p2p="native",
        ip_whitelist="none",
        history_limits=("Uses stage=past on the trade list; no history cap is documented. Time shown is "
                        "creation time (no completion time in the list). Fees are not in the list."),
        region_notes=("Operates in 187 countries per its own site; Nigeria availability not checked. UK "
                      "access ended 17 Nov 2025 and India services ended."),
        status="fixture_tested",
        category="p2p",
    )
    default_base_url = "https://api.localcoinswap.com"

    def __init__(self, credentials, http: Optional[HttpClient] = None, clock=None, base_url=None):
        kwargs = {} if clock is None else {"clock": clock}
        # 60 requests/minute documented -> at most one call per second.
        super().__init__(credentials, http or HttpClient(min_interval=1.05), base_url=base_url, **kwargs)

    # ------------------------------------------------------------------ http plumbing
    def _get(self, path: str, params: Optional[list[tuple[str, str]]] = None, auth: bool = True) -> Any:
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = f"ApiKey {self.credentials.get('api_key', '')}"
        req = HttpRequest("GET", f"{self.base_url}{path}", query=urlencode(params or []), headers=headers)
        resp: HttpResponse = self.http.send(req)
        try:
            body = json.loads(resp.text, parse_float=Decimal) if resp.text else None
        except ValueError:
            body = None
        if resp.status >= 400 or (isinstance(body, dict) and body.get("error") is True):
            code = body.get("code") if isinstance(body, dict) else None
            msg = body.get("message") if isinstance(body, dict) else (resp.text or "")[:200]
            raise ApiError(resp.status, code, str(msg))
        return body

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        # Documented as the list of supported coins; calls without a key are allowed on public endpoints.
        resp = self.http.send(HttpRequest("GET", f"{self.base_url}/api/v2/currencies/active-cryptos/",
                                          headers={"Accept": "application/json"}))
        return {"ok": resp.status < 400, "status": resp.status}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        body = self._get("/api/v2/trades/list/", [("stage", "past"), ("limit", "1")])
        if not isinstance(body, dict) or "results" not in body:
            return VerifyResult(ok=False, message="Unexpected response from LocalCoinSwap trade list.")
        return VerifyResult(
            ok=True,
            account_label=self.credentials.get("username", ""),
            permissions_found=["read (inferred: the trade list answered)"],
            warnings=[
                "LocalCoinSwap does not tell us which scopes this key holds. Open Preferences > API and "
                "confirm it has the READ scope only; revoke it and create a new one if it also has "
                "'trade' or 'wallet'.",
            ],
            message=f"OK: trade list reachable ({body.get('count', '?')} trades reported).",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        if kind is not Kind.P2P_ORDER:
            raise UnsupportedError(f"localcoinswap does not provide {kind.value}")
        me = (self.credentials.get("username") or "").strip().lower()
        keep_cancelled = str(self.credentials.get("include_cancelled", "")).strip().lower() in ("1", "true", "yes")
        offset = 0
        events: list[LedgerEvent] = []
        for _ in range(_MAX_PAGES):
            body = self._get("/api/v2/trades/list/", [
                ("stage", "past"), ("ordering", "-time_created"),
                ("limit", str(_PAGE)), ("offset", str(offset)),
            ])
            results = (body or {}).get("results") or []
            if not results:
                break
            for rec in results:
                ev = self._normalise(rec, me)
                if not (since <= ev.ts < until):
                    continue
                if ev.status != "completed" and not (keep_cancelled and ev.status == "cancelled"):
                    continue
                events.append(ev)
            oldest = min(from_s(r["time_created"]) for r in results if r.get("time_created") is not None)
            if oldest < since or not (body or {}).get("next"):
                break  # list is newest first: everything further on is older than the window
            offset += len(results)
        yield from sorted(events, key=lambda e: e.ts)

    # ------------------------------------------------------------------ normalisation
    def _normalise(self, rec: dict, me: str) -> LedgerEvent:
        buyer = ((rec.get("buyer") or {}).get("username") or "")
        seller = ((rec.get("seller") or {}).get("username") or "")
        if me and me == buyer.lower():
            side, other = Side.BUY, seller
        elif me and me == seller.lower():
            side, other = Side.SELL, buyer
        else:
            raise SourceError(
                f"LocalCoinSwap trade {rec.get('uuid')}: your username '{self.credentials.get('username')}' "
                "is neither the buyer nor the seller. Check the username in the connection settings.")
        coin = rec.get("coin_currency") or (rec.get("offer") or {}).get("coin_currency") or {}
        fiat = rec.get("fiat_currency") or (rec.get("offer") or {}).get("fiat_currency") or {}
        coin_qty, fiat_qty = _dec(rec.get("coin_amount")), _dec(rec.get("fiat_amount"))
        price = (fiat_qty / coin_qty) if coin_qty and fiat_qty is not None and coin_qty != 0 else None
        pm = ((rec.get("offer") or {}).get("payment_method") or {}).get("name")
        return LedgerEvent(
            source="localcoinswap",
            kind=Kind.P2P_ORDER,
            external_id=str(rec["uuid"]),
            ts=from_s(rec["time_created"]),
            side=side,
            base_asset=(coin.get("symbol") or "").upper() or None,
            base_qty=coin_qty,
            quote_asset=(fiat.get("symbol") or "").upper() or None,
            quote_qty=fiat_qty,
            price=price,
            status=map_status(rec.get("status")),
            counterparty=other or None,
            payment_method=pm,
            payment_reference=str(rec["uuid"]),
            network=coin.get("token_standard") or None,
            raw=json.loads(json.dumps(rec, default=str)),
        )


CONNECTOR = LocalCoinSwapConnector
