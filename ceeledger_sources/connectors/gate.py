"""Gate.io (APIv4) read-only connector.

Docs used (read 2026-12-07/08):
  * Auth/signing    https://www.gate.com/docs/developers/apiv4/en/#authentication
  * Key info        https://www.gate.com/docs/developers/apiv4/en/account/   GET /account/main_keys, GET /account/detail
  * Spot trades     https://www.gate.com/docs/developers/apiv4/en/spot/      GET /spot/my_trades, GET /spot/time
  * Wallet records  https://www.gate.com/docs/developers/apiv4/en/wallet/    GET /wallet/deposits, GET /wallet/withdrawals
  * P2P history     https://www.gate.com/docs/developers/apiv4/en/p2p/       POST /p2p/merchant/transaction/get_completed_transaction_list

READ-ONLY GUARANTEE: every request goes through ``_call``. It only allows ``GET`` and ONE named
read-only ``POST`` (the P2P order *history list*; Gate documents it as POST because the filter is a JSON
body). No order, cancel, transfer or withdrawal endpoint exists in this module.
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
from ..core.signing import from_ms, from_s, hmac_hex, sha512_hex

API_PREFIX = "/api/v4"

# The ONLY non-GET call this module may make (documented read-only history list).
_P2P_LIST = "/p2p/merchant/transaction/get_completed_transaction_list"
_READ_ONLY_POSTS = frozenset({_P2P_LIST})

_AUTH_LABELS = {"INVALID_CREDENTIALS", "INVALID_KEY", "IP_FORBIDDEN", "INVALID_SIGNATURE",
                "MISSING_REQUIRED_HEADER", "REQUEST_EXPIRED", "ACCOUNT_LOCKED"}
_PERM_LABELS = {"READ_ONLY", "FORBIDDEN"}
_RATE_LABELS = {"TOO_MANY_REQUESTS"}

DEFAULT_P2P_CRYPTO = ("USDT", "USDC", "BTC", "ETH")
DEFAULT_P2P_FIAT = ("NGN",)

# Gate paging caps (docs): my_trades limit<=1000 and limit*(page-1) <= 100000.
_TRADES_LIMIT = 1000
_TRADES_MAX_OFFSET = 100_000


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _ts_seconds(v: Any) -> Optional[datetime]:
    d = _dec(v)
    if d is None or d <= 0:
        return None
    return from_s(d)


def _flat(rows: Any) -> list:
    """Docs examples show a list nested inside a list for withdrawals; accept both shapes."""
    out: list = []
    for r in rows or []:
        if isinstance(r, list):
            out.extend(x for x in r if isinstance(x, dict))
        elif isinstance(r, dict):
            out.append(r)
    return out


def _csv(v: Optional[str], default: tuple[str, ...]) -> list[str]:
    items = [s.strip().upper() for s in (v or "").replace(";", ",").split(",") if s.strip()]
    return items or list(default)


class GateConnector(Connector):
    info = SourceInfo(
        slug="gate",
        name="Gate.io",
        docs_url="https://www.gate.com/docs/developers/apiv4/en/",
        auth_fields=(
            AuthField("api_key", "API key", secret=False, help="Gate > Account > APIv4 Keys."),
            AuthField("api_secret", "API secret", secret=True, help="Shown once when the key is created."),
            AuthField("p2p_fiat", "P2P fiat currencies", secret=False, required=False,
                      help="Comma separated, default NGN. Only used for the P2P history import."),
            AuthField("p2p_crypto", "P2P crypto currencies", secret=False, required=False,
                      help="Comma separated, default USDT,USDC,BTC,ETH. Gate needs one crypto/fiat pair per P2P query."),
        ),
        required_permissions=(
            "Spot/Margin: Read-only",
            "Wallet: Read-only (deposit and withdrawal records)",
            "Everything else disabled (never Read-Write, never Withdrawal)",
        ),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER}),
        p2p="partial",
        ip_whitelist="optional",
        history_limits=(
            "Spot trades, deposits and withdrawals: Gate allows at most 30 days per request; the connector walks "
            "29-day windows (trade filters apply to order END time). The documented spot trade paging cap is "
            "100,000 rows per window. P2P history uses Gate's P2P Merchant API (merchant-style endpoint, may "
            "not be open to every account) and must be queried per crypto/fiat pair in 89-day windows."
        ),
        region_notes=(
            "The docs list no blocked regions. Gate's US entity has its own docs and host "
            "(https://api.gate.us) - pass it as base_url if your account is a Gate.US account."
        ),
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.gateio.ws"

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = None,  # type: ignore[assignment]
        base_url: Optional[str] = None,
    ) -> None:
        import time as _time

        # Docs: 200 requests / 10 s per endpoint for wallet/spot private endpoints.
        super().__init__(credentials, http or HttpClient(min_interval=0.06), clock or _time.time, base_url)

    # ------------------------------------------------------------------ transport
    def _sign(self, method: str, full_path: str, query: str, body: str, ts: str) -> str:
        """HexEncode(HMAC_SHA512(secret, METHOD\\n/api/v4/path\\nquery\\nhex(SHA512(body))\\nts))."""
        msg = "\n".join([method, full_path, query, sha512_hex(body), ts])
        return hmac_hex(self.credentials["api_secret"], msg, "sha512")

    def _call(self, method: str, path: str, params: Optional[dict] = None, body: Optional[dict] = None,
              auth: bool = True) -> Any:
        method = method.upper()
        if method != "GET" and not (method == "POST" and path in _READ_ONLY_POSTS):
            raise SourceError(f"refusing {method} {path}: this connector is read-only")
        query = urlencode(params or {})
        body_text = json.dumps(body, separators=(",", ":")) if body is not None else None
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        full_path = API_PREFIX + path
        if auth:
            self.require_credentials()
            ts = str(int(self.clock()))
            headers.update({
                "KEY": self.credentials["api_key"],
                "Timestamp": ts,
                "SIGN": self._sign(method, full_path, query, body_text or "", ts),
            })
        try:
            resp = self.http.send(HttpRequest(method, self.base_url + full_path, query, headers, body_text))
        except AuthError as e:                      # HttpClient maps 401/403 to AuthError; keep Gate's label
            self._raise_for_label(str(e), 403)
            raise
        if resp.status >= 400:
            self._raise_for_label(resp.text, resp.status)
        try:
            return json.loads(resp.text, parse_float=Decimal) if resp.text else None
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON response: {resp.text[:120]!r}")

    @staticmethod
    def _raise_for_label(text: str, status: int) -> None:
        label, message = "", text[:300]
        try:
            start = text.index("{")
            obj = json.loads(text[start:])
            label = str(obj.get("label", ""))
            message = str(obj.get("message") or obj.get("detail") or message)
        except (ValueError, AttributeError):
            for cand in _AUTH_LABELS | _PERM_LABELS | _RATE_LABELS:
                if cand in text:
                    label = cand
                    break
        if label == "IP_FORBIDDEN":
            raise AuthError("Gate IP_FORBIDDEN: this machine's IP is not in the API key's IP whitelist. "
                            "Add the IP or remove the whitelist. " + message)
        if label == "REQUEST_EXPIRED":
            raise AuthError("Gate REQUEST_EXPIRED: Timestamp differs from server time by more than 60 s. "
                            "Check this machine's clock (NTP). " + message)
        if label in _AUTH_LABELS:
            raise AuthError(f"Gate {label}: {message}")
        if label in _PERM_LABELS:
            raise SourcePermissionError(f"Gate {label}: {message}")
        if label in _RATE_LABELS or status == 429:
            raise RateLimitError(f"Gate {label or 'rate limit'}: {message}")
        if status in (401, 403):
            raise AuthError(f"Gate HTTP {status}: {message}")
        raise ApiError(status, label or None, message)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        res = self._call("GET", "/spot/time", auth=False) or {}
        server_ms = int(Decimal(str(res.get("server_time", 0))))
        return {"ok": True, "server_time": from_ms(server_ms).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "skew_ms": int(self.clock() * 1000) - server_ms}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        warnings: list[str] = []
        my_key = self.credentials["api_key"]
        entry: Optional[dict] = None
        listing: Any = None
        try:
            listing = self._call("GET", "/account/main_keys")
        except (SourceError,) as e:
            # main_keys may be refused for sub-account keys / keys without account permission.
            detail = self._call("GET", "/account/detail")   # raises again if the key itself is bad
            warnings.append(f"Could not read this key's permission list ({e}). Open the key in Gate's APIv4 "
                            "page and confirm every permission is Read-only.")
            return self._verify_from_detail(detail, warnings)
        for k in listing if isinstance(listing, list) else []:
            masked = k.get("key") if isinstance(k, dict) else None
            if isinstance(masked, dict):
                masked = masked.get("key")
            prefix = str(masked or "").rstrip("*")
            if prefix and my_key.startswith(prefix):
                entry = k
                break
        if entry is None:
            warnings.append("Key accepted, but it was not found in /account/main_keys (sub-account key?). "
                            "Permissions could not be inspected - confirm they are Read-only in Gate's APIv4 page.")
            detail = self._call("GET", "/account/detail")
            return self._verify_from_detail(detail, warnings)

        perms = entry.get("perms") or []
        found = sorted(f"{p.get('name')}:{'read' if p.get('read_only') else 'read-write'}" for p in perms)
        risky = [f"{p.get('name')}:read-write" for p in perms if not p.get("read_only")]
        names_ro = {p.get("name") for p in perms if p.get("read_only")}
        if risky:
            risky.insert(0, "read_write_permissions: key can place orders / move funds. Create a key with every "
                            "permission set to Read-only")
        for needed, why in (("spot", "spot trades"), ("wallet", "deposits and withdrawals")):
            if needed not in {p.get("name") for p in perms}:
                warnings.append(f"Key has no '{needed}' permission, so {why} cannot be imported.")
        if entry.get("state") not in (None, 1):
            warnings.append(f"API key state is {entry.get('state')} (1 = normal, 2 = locked, 3 = frozen).")
        if not entry.get("ip_whitelist"):
            warnings.append("No IP whitelist on this key. Bind the CeeLedger server IP in Gate's APIv4 page.")
        warnings.append("P2P history uses Gate's P2P Merchant API; if that import fails, the key or account "
                        "may not be allowed to use it.")
        return VerifyResult(
            ok=True,
            account_label=f"UID {entry.get('user_id', '')}".strip(),
            permissions_found=found or sorted(names_ro),
            risky_permissions=risky,
            warnings=warnings,
            message="Key accepted." if not risky else "Key accepted but has write rights - replace it with a Read-only key.",
        )

    def _verify_from_detail(self, detail: Any, warnings: list[str]) -> VerifyResult:
        d = detail if isinstance(detail, dict) else {}
        if not d.get("ip_whitelist"):
            warnings.append("No IP whitelist on this key. Bind the CeeLedger server IP in Gate's APIv4 page.")
        return VerifyResult(
            ok=True,
            account_label=f"UID {d.get('user_id', '')}".strip(),
            permissions_found=["permissions_unknown"],
            risky_permissions=[],
            warnings=warnings,
            message="Key accepted, but its permissions could not be inspected by the API.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.TRADE:
            yield from self._fetch_trades(since, until)
        elif kind == Kind.DEPOSIT:
            yield from self._fetch_wallet(since, until, deposit=True)
        elif kind == Kind.WITHDRAWAL:
            yield from self._fetch_wallet(since, until, deposit=False)
        elif kind == Kind.P2P_ORDER:
            yield from self._fetch_p2p(since, until)
        else:
            raise SourceError(f"gate does not provide {kind.value}")

    # ------------------------------------------------------------------ spot trades
    def _fetch_trades(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: from/to range must not exceed 30 days. Use 29-day windows, [from, to] in seconds.
        for start, end in iter_windows(since, until, 29):
            page = 1
            rows: list[dict] = []
            while True:
                if _TRADES_LIMIT * (page - 1) > _TRADES_MAX_OFFSET:
                    raise SourceError("Gate spot trades: more than 100,000 rows in one 29-day window; "
                                      "narrow the sync range")
                batch = self._call("GET", "/spot/my_trades", {
                    "limit": _TRADES_LIMIT, "page": page,
                    "from": int(start.timestamp()), "to": int(end.timestamp()) - 1,
                }) or []
                rows.extend(batch)
                if len(batch) < _TRADES_LIMIT:
                    break
                page += 1
            events = [e for e in (self._trade(r) for r in rows) if e and since <= e.ts < until]
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _trade(self, r: dict) -> Optional[LedgerEvent]:
        ts = None
        ms = _dec(r.get("create_time_ms"))
        if ms is not None and ms > 0:
            ts = from_ms(int(ms))
        ts = ts or _ts_seconds(r.get("create_time"))
        if ts is None or r.get("id") in (None, ""):
            return None
        pair = str(r.get("currency_pair", ""))
        base, _, pair_quote = pair.partition("_")
        quote = str(r.get("trade_quote") or pair_quote or "").upper() or None
        side = Side.BUY if str(r.get("side", "")).lower() == "buy" else Side.SELL
        amount, price = _dec(r.get("amount")), _dec(r.get("price"))
        quote_qty = _dec(r.get("deal"))
        if quote_qty is None and amount is not None and price is not None:
            quote_qty = amount * price
        fee, fee_ccy = _dec(r.get("fee")), str(r.get("fee_currency") or "").upper() or None
        gt_fee = _dec(r.get("gt_fee"))
        if (fee is None or fee == 0) and gt_fee:
            fee, fee_ccy = gt_fee, "GT"
        return LedgerEvent(
            source="gate", kind=Kind.TRADE, external_id=str(r["id"]), ts=ts, side=side,
            base_asset=base.upper() or None, base_qty=amount,
            quote_asset=quote, quote_qty=quote_qty, price=price,
            fee_asset=fee_ccy if fee is not None else None, fee_qty=fee,
            payment_reference=str(r.get("order_id") or "") or None,
            raw=r,
        )

    # ------------------------------------------------------------------ deposits / withdrawals
    @staticmethod
    def _deposit_status(s: Any) -> str:
        s = str(s)
        if s in ("DONE", "DEP_CREDITED"):
            return "completed"
        if s in ("BLOCKED", "INVALID"):
            return "failed"
        return "pending"            # REVIEW, PEND, TRACK, MANUAL, unknown

    @staticmethod
    def _withdraw_status(s: Any) -> str:
        s = str(s)
        if s == "DONE":
            return "completed"
        if s == "CANCEL":
            return "cancelled"
        if s in ("FAIL", "INVALID"):
            return "failed"
        return "pending"            # REQUEST, MANUAL, BCODE, EXTPEND, VERIFY, PROCES, PEND, DMOVE, REVIEW

    def _fetch_wallet(self, since: datetime, until: datetime, deposit: bool) -> Iterator[LedgerEvent]:
        path = "/wallet/deposits" if deposit else "/wallet/withdrawals"
        limit = 100
        for start, end in iter_windows(since, until, 29):      # docs: range must not exceed 30 days
            rows: list[dict] = []
            offset = 0
            while True:
                batch = _flat(self._call("GET", path, {
                    "from": int(start.timestamp()), "to": int(end.timestamp()) - 1,
                    "limit": limit, "offset": offset,
                }))
                rows.extend(batch)
                if len(batch) < limit:
                    break
                offset += limit
            events = []
            for r in rows:
                ev = self._deposit(r) if deposit else self._withdrawal(r)
                if ev and since <= ev.ts < until:
                    events.append(ev)
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _deposit(self, r: dict) -> Optional[LedgerEvent]:
        ts, ext = _ts_seconds(r.get("timestamp")), str(r.get("id") or r.get("txid") or "")
        if ts is None or not ext:
            return None
        return LedgerEvent(
            source="gate", kind=Kind.DEPOSIT, external_id=ext, ts=ts,
            base_asset=str(r.get("currency", "")).upper() or None, base_qty=_dec(r.get("amount")),
            status=self._deposit_status(r.get("status")),
            tx_hash=r.get("txid") or None, address=r.get("address") or None,
            network=r.get("chain") or None, raw=r,
        )

    def _withdrawal(self, r: dict) -> Optional[LedgerEvent]:
        ts, ext = _ts_seconds(r.get("timestamp")), str(r.get("id") or r.get("txid") or "")
        if ts is None or not ext:
            return None
        coin = str(r.get("currency", "")).upper() or None
        fee = _dec(r.get("fee"))
        return LedgerEvent(
            source="gate", kind=Kind.WITHDRAWAL, external_id=ext, ts=ts,
            base_asset=coin, base_qty=_dec(r.get("amount")),
            fee_asset=coin if fee is not None else None, fee_qty=fee,
            status=self._withdraw_status(r.get("status")),
            tx_hash=r.get("txid") or None, address=r.get("address") or None,
            network=r.get("chain") or None, raw=r,
        )

    # ------------------------------------------------------------------ P2P (merchant API)
    @staticmethod
    def _p2p_status(s: Any) -> str:
        s = str(s)
        if s in ("finished", "bclosed"):
            return "completed"
        if s in ("cancel", "expired", "sclosed"):
            return "cancelled"
        return "pending"            # unpay, paid, unconfirmed, locked

    def _fetch_p2p(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        """POST /p2p/merchant/transaction/get_completed_transaction_list (read-only history query).

        Needs one (crypto, fiat) pair per query. The docs' default range is 89 days, so that is the
        window size. Whether ordinary (non-merchant) accounts may call it is NOT documented.
        """
        per_page = 200
        for fiat in _csv(self.credentials.get("p2p_fiat"), DEFAULT_P2P_FIAT):
            for crypto in _csv(self.credentials.get("p2p_crypto"), DEFAULT_P2P_CRYPTO):
                for start, end in iter_windows(since, until, 89):
                    rows: list[dict] = []
                    page = 1
                    while True:
                        res = self._call("POST", _P2P_LIST, body={
                            "crypto_currency": crypto, "fiat_currency": fiat, "status": "completed",
                            "start_time": int(start.timestamp()), "end_time": int(end.timestamp()) - 1,
                            "page": page, "per_page": per_page,
                        })
                        if not isinstance(res, dict):
                            raise ApiError(200, None, "unexpected P2P response shape")
                        code = res.get("code", 0)
                        if code not in (0, "0"):
                            raise ApiError(200, code, f"P2P history refused: {res.get('message', '')}")
                        batch = (res.get("data") or {}).get("list") or []
                        rows.extend(batch)
                        if len(batch) < per_page:
                            break
                        page += 1
                    events = [e for e in (self._p2p(r) for r in rows) if e and since <= e.ts < until]
                    yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _p2p(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ts_seconds(r.get("timestamp"))
        if ts is None or r.get("txid") in (None, ""):
            return None
        side = Side.BUY if str(r.get("type_buy")) == "1" else Side.SELL
        return LedgerEvent(
            source="gate", kind=Kind.P2P_ORDER, external_id=str(r["txid"]), ts=ts, side=side,
            base_asset=str(r.get("currency_type", "")).upper() or None, base_qty=_dec(r.get("amount")),
            quote_asset=str(r.get("want_type", "")).upper() or None, quote_qty=_dec(r.get("total")),
            price=_dec(r.get("rate")),
            status=self._p2p_status(r.get("status")),
            counterparty=r.get("its_nick") or r.get("its_realname") or None,
            payment_method=r.get("sel_paytype") or None,
            payment_reference=str(r["txid"]),
            raw=r,
        )


CONNECTOR = GateConnector
