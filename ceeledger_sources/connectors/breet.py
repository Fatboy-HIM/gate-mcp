"""Breet (Nigeria / Ghana crypto -> local currency) read-only connector.

Docs: https://docs.breet.io  (API overview, pagination, rate limiting, webhooks, OpenAPI spec read 2026-12).
Base URL  https://api.breet.io/v1
Auth      three headers on every call: ``x-app-id``, ``x-app-secret``, ``X-Breet-Env`` (``sandbox`` or
          ``production``). No HMAC, no bearer token.
Limits    500 requests/minute per integration per route (default); ``Retry-After`` on 429.
Paging    ``page`` (1-indexed) + ``size``; ``meta.hasNextPage`` / ``meta.nextPage`` say when to stop.

IMPORTANT - who this is for: the Breet API belongs to the *Breet business / partner* product
(partners.breet.io, KYB required). A person using only the consumer Breet app cannot create an App
ID / App Secret; their history stays CSV / screenshot only. Everything below is what a partner
integration can read.

Only GET requests are ever issued. Nothing here can generate addresses, withdraw, convert or change
settings. NOTE: Breet documents no read-only key scope, so the App Secret CAN withdraw. Treat it
like a bank password.

Mapping
  GET /trades/transactions   (crypto deposits, auto-converted)  -> Kind.CONVERT  (crypto -> NGN/GHS/USD)
  GET /payments/withdrawals  currency ngn|ghs (bank payout)     -> Kind.FIAT_WITHDRAWAL
                             currency usd (stablecoin / UTXO)   -> Kind.WITHDRAWAL
The bank narration printed on the payout (``meta.narration``) goes to ``payment_reference``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, SourceError, ParseError
from ..core.http import HttpClient, HttpRequest, HttpResponse
from ..core.models import AuthField, Kind, LedgerEvent, SourceInfo, VerifyResult

_SIZE = 100            # docs default is 10; maximum is not documented (NOT VERIFIED) - 100 is conservative
_MAX_PAGES = 5000      # runaway-loop guard
_FIAT = {"NGN", "GHS", "USD"}


def _parse(text: str) -> Any:
    """Parse JSON keeping every number as Decimal (Breet sends amounts as JSON numbers)."""
    return json.loads(text, parse_float=Decimal, parse_int=Decimal) if text else None


def _plain(o: Any) -> Any:
    """Make a Decimal-bearing structure JSON-serialisable for ``raw`` (numbers become strings)."""
    if isinstance(o, Decimal):
        return format(o, "f")
    if isinstance(o, dict):
        return {k: _plain(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_plain(v) for v in o]
    return o


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    if isinstance(v, Decimal):
        return v
    try:
        return Decimal(str(v).strip())
    except InvalidOperation:
        raise ParseError(f"not a number: {str(v)[:40]!r}") from None


def _ts(v: Any) -> Optional[datetime]:
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


_TRADE_STATUS = {"completed": "completed", "pending": "pending", "flagged": "pending", "deleted": "failed"}
_WD_STATUS = {"completed": "completed", "pending": "pending", "processing": "pending",
              "reversed": "failed", "rejected": "failed"}


class BreetConnector(Connector):
    info = SourceInfo(
        slug="breet",
        name="Breet (business / partner API)",
        docs_url="https://docs.breet.io/api-reference/introduction",
        auth_fields=(
            AuthField("app_id", "App ID", secret=False,
                      help="Breet API dashboard (partners.breet.io) > Developer > Integration tab."),
            AuthField("app_secret", "App Secret", secret=True,
                      help="Same page. Sent as the x-app-secret header. Regenerating it invalidates the old one."),
            AuthField("environment", "Environment", secret=False, required=False,
                      help="'production' (default) or 'sandbox'. Sent as the X-Breet-Env header."),
        ),
        required_permissions=("None selectable: Breet documents no per-key scopes. "
                              "The App Secret has full API access (it can also withdraw).",),
        supports=frozenset({Kind.CONVERT, Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL}),
        p2p="none",
        ip_whitelist="optional",
        history_limits=("Business/partner accounts only; consumer Breet app history is CSV only. "
                        "The list endpoints take no date filter, so the full history is paged and filtered "
                        "locally. No history cap is documented. Deposit records carry an asset id; symbols "
                        "come from GET /trades/assets."),
        region_notes="Fiat settlement: Nigeria (NGN) and Ghana (GHS) only.",
        status="fixture_tested",
        category="ramp",
    )
    default_base_url = "https://api.breet.io/v1"

    def __init__(self, credentials, http: Optional[HttpClient] = None, clock=None, base_url=None):
        # 500 req/min per route documented -> 0.15s spacing keeps us far below it.
        kwargs = {} if clock is None else {"clock": clock}
        super().__init__(credentials, http or HttpClient(min_interval=0.15), base_url=base_url, **kwargs)
        self._assets: Optional[dict[str, dict]] = None

    # ------------------------------------------------------------------ http plumbing
    @property
    def _env(self) -> str:
        env = (self.credentials.get("environment") or "production").strip().lower()
        return env if env in ("sandbox", "production") else "production"

    def _headers(self, auth: bool = True) -> dict[str, str]:
        h = {"Accept": "application/json", "X-Breet-Env": self._env}
        if auth:
            h["x-app-id"] = self.credentials.get("app_id", "")
            h["x-app-secret"] = self.credentials.get("app_secret", "")
        return h

    def _get(self, path: str, params: Optional[list[tuple[str, str]]] = None, auth: bool = True) -> Any:
        req = HttpRequest(method="GET", url=f"{self.base_url}{path}",
                          query=urlencode(params or []), headers=self._headers(auth))
        resp: HttpResponse = self.http.send(req)
        try:
            body = _parse(resp.text)
        except ValueError:
            body = None
        if resp.status >= 400 or (isinstance(body, dict) and body.get("success") is False):
            msg = body.get("message") if isinstance(body, dict) else resp.text[:200]
            raise ApiError(resp.status, None, str(msg))
        return body

    def _paged(self, path: str, extra: Optional[list[tuple[str, str]]] = None) -> Iterator[dict]:
        page = 1
        for _ in range(_MAX_PAGES):
            body = self._get(path, [("page", str(page)), ("size", str(_SIZE))] + list(extra or []))
            rows = (body or {}).get("data") or []
            if not isinstance(rows, list):
                return
            yield from rows
            meta = (body or {}).get("meta") or {}
            nxt = meta.get("nextPage")
            if meta.get("hasNextPage") and nxt and int(nxt) > page:
                page = int(nxt)
                continue
            if not meta and len(rows) >= _SIZE:      # defensive: no meta at all, keep going
                page += 1
                continue
            return

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        # Breet documents no public endpoint. An unauthenticated call that answers 401 still proves the
        # host is reachable and the TLS/proxy path works.
        try:
            self._get("/trades/assets", auth=False)
            return {"ok": True, "authenticated": False, "environment": self._env}
        except AuthError:
            return {"ok": True, "authenticated": False, "environment": self._env,
                    "note": "host reachable; endpoints need App ID + App Secret"}
        except ApiError as e:
            if e.status in (400, 401, 403, 422):
                return {"ok": True, "authenticated": False, "environment": self._env, "note": str(e)}
            raise

    def verify(self) -> VerifyResult:
        self.require_credentials()
        try:
            body = self._get("/users/fetch-integration")
        except AuthError as e:
            return VerifyResult(ok=False, message=f"Breet rejected the credentials: {e}")
        except ApiError as e:
            return VerifyResult(ok=False, message=str(e))
        d = (body or {}).get("data") or {}
        user = d.get("user") or {}
        label = d.get("merchantReference") or user.get("name") or d.get("id") or ""
        warnings = [
            "Breet documents no read-only scope: this App Secret can also create withdrawals. CeeLedger only "
            "ever sends GET requests, but store the secret like a password and IP-restrict the integration "
            "(Breet supports IP allow-listing; ask your Breet contact).",
            "The integration record contains your webhook signing secret; CeeLedger discards it and never logs it.",
        ]
        if self._env == "sandbox":
            warnings.append("Environment is 'sandbox': this shows test data, not your real history.")
        if d.get("isActive") is False:
            warnings.append("Breet reports this integration as not active.")
        return VerifyResult(
            ok=True,
            account_label=str(label),
            permissions_found=["read:account", "read:transactions", "read:withdrawals"],
            risky_permissions=["withdraw (unrestricted App Secret; Breet has no scope selection)"],
            warnings=warnings,
            message=f"Breet {self._env} credentials accepted.",
        )

    # ------------------------------------------------------------------ assets
    def _asset_map(self) -> dict[str, dict]:
        if self._assets is None:
            self._assets = {}
            try:
                body = self._get("/trades/assets")
                for a in (body or {}).get("data") or []:
                    if a.get("id"):
                        self._assets[str(a["id"])] = a
            except SourceError:
                pass   # fall back to deriving the symbol from the icon file name
        return self._assets

    def _symbol(self, tx: dict) -> tuple[Optional[str], Optional[str]]:
        a = self._asset_map().get(str(tx.get("asset") or ""))
        if a:
            net = a.get("network")
            return (str(a.get("symbol") or "").upper() or None, str(net) if net else None)
        # e.g. https://assets.breet.io/dev/sell/assets/SOL_TEST.png -> SOL
        icon = str(tx.get("avatar") or "").rsplit("/", 1)[-1].split(".")[0]
        sym = icon.split("_")[0].upper() if icon else ""
        return (sym or None, None)

    # ------------------------------------------------------------------ fetch
    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.CONVERT:
            rows = ((self._trade(r), r) for r in self._paged("/trades/transactions"))
        elif kind in (Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL):
            want_fiat = kind == Kind.FIAT_WITHDRAWAL
            rows = ((self._withdrawal(r), r) for r in self._paged("/payments/withdrawals")
                    if (str(r.get("currency") or "").upper() in ("NGN", "GHS")) == want_fiat)
        else:
            from ..core.errors import UnsupportedError
            raise UnsupportedError(f"breet does not provide {kind.value}")
        out = [ev for ev, _ in rows if ev is not None and since <= ev.ts < until]
        out.sort(key=lambda e: e.ts)
        yield from out

    # ------------------------------------------------------------------ normalisation
    def _trade(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ts(r.get("createdAt"))
        if ts is None or not r.get("id"):
            return None
        sym, network = self._symbol(r)
        cur = str(r.get("currency") or "NGN").upper()
        # ``amount`` is the credited value in the wallet currency; ``feeAmount`` the platform fee in the
        # same currency. Per the docs example the two add up to amountReceived * rate (see research notes).
        return LedgerEvent(
            source="breet", kind=Kind.CONVERT, external_id=str(r["id"]), ts=ts,
            base_asset=sym, base_qty=_dec(r.get("cryptoReceived")),
            quote_asset=cur, quote_qty=_dec(r.get("amount")),
            fee_asset=cur if r.get("feeAmount") is not None else None, fee_qty=_dec(r.get("feeAmount")),
            status=_TRADE_STATUS.get(str(r.get("status") or "").lower(), "pending"),
            payment_method="Crypto deposit (Breet)",
            tx_hash=r.get("txHash") or None,
            address=r.get("address") or None,
            network=network,
            raw=_plain(r),
        )

    @staticmethod
    def _payout(r: dict) -> Optional[Decimal]:
        """Amount that actually reaches the destination, in the withdrawal currency."""
        paid = _dec(r.get("payoutAmount"))
        if paid is not None:
            return paid
        orig, amt, fee = _dec(r.get("originalAmount")), _dec(r.get("amount")), _dec(
            r.get("fee") if r.get("fee") is not None else (r.get("meta") or {}).get("fee"))
        if orig is None:
            return amt
        if amt is not None and amt > orig:      # business bears the fee: it was added on top
            return orig
        if fee is not None and orig - fee > 0:  # user bears the fee: deducted from the payout
            return orig - fee
        return orig

    def _withdrawal(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ts(r.get("createdAt"))
        if ts is None or not r.get("id"):
            return None
        meta = r.get("meta") or {}
        cur = str(r.get("currency") or "").upper()
        status = _WD_STATUS.get(str(r.get("status") or "").lower(), "pending")
        fee = _dec(r.get("fee") if r.get("fee") is not None else meta.get("fee"))
        if cur in ("NGN", "GHS"):
            bank = meta.get("bankName") or ""
            return LedgerEvent(
                source="breet", kind=Kind.FIAT_WITHDRAWAL, external_id=str(r["id"]), ts=ts,
                base_asset=cur, base_qty=self._payout(r),
                fee_asset=cur if fee is not None else None, fee_qty=fee,
                status=status,
                counterparty=meta.get("accountName") or None,
                payment_method=f"Bank Transfer ({bank})" if bank else "Bank Transfer",
                payment_reference=meta.get("narration") or None,
                raw=_plain(r),
            )
        token = str(meta.get("token") or meta.get("symbol") or "").upper() or None
        crypto_amt = _dec(r.get("cryptoAmount"))
        qty = crypto_amt if crypto_amt is not None else self._payout(r)   # stablecoins are 1 USD each
        fee_crypto = _dec(r.get("feeCrypto"))
        return LedgerEvent(
            source="breet", kind=Kind.WITHDRAWAL, external_id=str(r["id"]), ts=ts,
            base_asset=token, base_qty=qty,
            fee_asset=token if (fee_crypto is not None or fee is not None) else None,
            fee_qty=fee_crypto if fee_crypto is not None else fee,
            status=status,
            payment_reference=r.get("externalId") or None,
            tx_hash=r.get("txHash") or None,
            address=meta.get("walletAddress") or None,
            network=meta.get("network") or None,
            raw=_plain(r),
        )


CONNECTOR = BreetConnector
