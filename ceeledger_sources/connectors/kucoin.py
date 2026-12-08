"""KuCoin (classic REST v1) read-only connector.

Docs used (read 2026-12-07/08):
  * Auth/signing   https://www.kucoin.com/docs-new/authentication
  * Key info       https://www.kucoin.com/docs-new/rest/account-info/account-funding/get-apikey-info   GET /api/v1/user/api-key
  * Spot fills     https://www.kucoin.com/docs-new/rest/spot-trading/orders/get-trade-history          GET /api/v1/hf/fills
  * Old fills      https://www.kucoin.com/docs-new/abandoned-endpoints/spot-trading/orders/get-trade-history-old   GET /api/v1/fills
  * Ledgers        https://www.kucoin.com/docs-new/rest/account-info/account-funding/get-account-ledgers-spot-margin   GET /api/v1/accounts/ledgers
  * Deposits       https://www.kucoin.com/docs-new/rest/account-info/deposit/get-deposit-history       GET /api/v1/deposits
  * Withdrawals    https://www.kucoin.com/docs-new/rest/account-info/withdrawals/get-withdrawal-history GET /api/v1/withdrawals
  * Server time    https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-server-time       GET /api/v1/timestamp
  * Errors         https://www.kucoin.com/docs-new/error-code/spot , /error-code/http

READ-ONLY GUARANTEE: every request goes through ``_call`` which only allows ``GET``. No order, cancel,
transfer or withdrawal endpoint exists in this module. KuCoin documents no user-level P2P history API,
and Convert history needs the "Spot" (trade) permission, so neither is imported.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterator, Mapping, Optional
from urllib.parse import unquote, urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ..core.http import HttpClient, HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.pagination import iter_windows
from ..core.signing import epoch_ms, from_ms, hmac_b64, to_ms

_AUTH_CODES = {"400001", "400002", "400003", "400004", "400005", "400006"}
_PERM_CODES = {"400007"}
_RATE_CODES = {"429000"}

# Quote currencies tried when we have to guess symbols from ledger currencies.
_GUESS_QUOTES = ("USDT", "USDC")

_FILLS_PAGE = 500          # classic endpoints: pageSize 10..500
_HF_LIMIT = 100            # /hf/fills: limit max 100
_WINDOW_DAYS = 7           # fills: at most 7*24h per query
_WALLET_WINDOW_DAYS = 30   # deposits/withdrawals: window size NOT documented; 30 d is a conservative choice


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _ms(v: Any) -> Optional[datetime]:
    d = _dec(v)
    if d is None or d <= 0:
        return None
    return from_ms(int(d))


def _csv(v: Optional[str]) -> list[str]:
    return [s.strip().upper() for s in (v or "").replace(";", ",").split(",") if s.strip()]


class KuCoinConnector(Connector):
    info = SourceInfo(
        slug="kucoin",
        name="KuCoin",
        docs_url="https://www.kucoin.com/docs-new/authentication",
        auth_fields=(
            AuthField("api_key", "API key", secret=False, help="KuCoin > Profile > API Management."),
            AuthField("api_secret", "API secret", secret=True, help="Shown once when the key is created."),
            AuthField("passphrase", "API passphrase", secret=True,
                      help="The passphrase YOU typed when creating the key. KuCoin cannot show it again."),
            AuthField("key_version", "API key version", secret=False, required=False,
                      help="Shown on the API Management page next to the key. Default 3."),
            AuthField("symbols", "Spot symbols to import", secret=False, required=False,
                      help="Comma separated, e.g. BTC-USDT,USDT-NGN. KuCoin's fills endpoints need a symbol; "
                           "if empty CeeLedger tries to discover them from your ledger (slower, best-effort)."),
        ),
        required_permissions=(
            "General (read-only) ONLY",
            "Do NOT tick Spot Trading, Margin Trading, Futures Trading, Earn, Transfer, Withdrawal or Universal Transfer",
        ),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL}),
        p2p="none",
        ip_whitelist="optional",
        history_limits=(
            "Spot fills need one query per symbol in 7-day windows ('hf' fills only reach back 7 days; the "
            "older /api/v1/fills endpoint is queried for earlier history, retention not stated in the docs). "
            "Symbol discovery uses the account ledger (24 h per query, up to 1 year back). Deposits and "
            "withdrawals: window limit not stated in the docs (30-day windows used). "
            "No P2P history API is documented; Convert history needs the trade-level 'Spot' permission and is skipped."
        ),
        region_notes=(
            "The API docs list no blocked countries, but trading some tokens returns error 400500 in unsupported "
            "regions. KuCoin runs separate regional sites (siteType global/turkey/australia/europe/thailand); "
            "Australia users send header X-SITE-TYPE=australia on public calls."
        ),
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.kucoin.com"

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = None,  # type: ignore[assignment]
        base_url: Optional[str] = None,
    ) -> None:
        import time as _time

        super().__init__(credentials, http or HttpClient(min_interval=0.05), clock or _time.time, base_url)

    # ------------------------------------------------------------------ transport
    def _headers(self, method: str, endpoint: str, body: str, ts: str) -> dict[str, str]:
        """KC-API-SIGN = base64(HMAC_SHA256(secret, timestamp + METHOD + endpoint(+query) + body));
        KC-API-PASSPHRASE = base64(HMAC_SHA256(secret, passphrase))."""
        secret = self.credentials["api_secret"]
        return {
            "KC-API-KEY": self.credentials["api_key"],
            "KC-API-SIGN": hmac_b64(secret, ts + method + endpoint + body),
            "KC-API-TIMESTAMP": ts,
            "KC-API-PASSPHRASE": hmac_b64(secret, self.credentials["passphrase"]),
            "KC-API-KEY-VERSION": str(self.credentials.get("key_version") or "3"),
            "Content-Type": "application/json",
        }

    def _call(self, method: str, path: str, params: Optional[dict] = None, auth: bool = True) -> Any:
        method = method.upper()
        if method != "GET":
            raise SourceError(f"refusing {method} {path}: this connector is read-only")
        query = urlencode(params or {})
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if auth:
            self.require_credentials()
            # Docs: the URL that is signed must be the NOT url-encoded form.
            endpoint = path + (("?" + unquote(query)) if query else "")
            headers = self._headers(method, endpoint, "", str(epoch_ms(self.clock())))
        try:
            resp = self.http.send(HttpRequest(method, self.base_url + path, query, headers, None))
        except AuthError as e:                       # HttpClient maps 401/403 to AuthError; keep KuCoin's code
            self._raise_for_code(str(e), 403)
            raise
        try:
            data = json.loads(resp.text, parse_float=Decimal) if resp.text else {}
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON response: {resp.text[:120]!r}")
        if resp.status >= 400 or (isinstance(data, dict) and str(data.get("code", "200000")) != "200000"):
            self._raise_for_code(resp.text, resp.status)
        return data.get("data") if isinstance(data, dict) else data

    @staticmethod
    def _raise_for_code(text: str, status: int) -> None:
        code, msg = "", text[:300]
        try:
            obj = json.loads(text[text.index("{"):])
            code = str(obj.get("code", ""))
            msg = str(obj.get("msg") or obj.get("message") or msg)
        except (ValueError, AttributeError):
            for c in _AUTH_CODES | _PERM_CODES | _RATE_CODES:
                if c in text:
                    code = c
                    break
        if code == "400002":
            raise AuthError("KuCoin 400002: KC-API-TIMESTAMP invalid. Check this machine's clock (NTP). " + msg)
        if code == "400004":
            raise AuthError("KuCoin 400004: passphrase error. Re-enter the passphrase you chose when creating the key. " + msg)
        if code == "400006":
            raise AuthError("KuCoin 400006: this machine's IP is not on the API key's whitelist. "
                            "Add the IP or remove the whitelist. " + msg)
        if code in _AUTH_CODES:
            raise AuthError(f"KuCoin {code}: {msg}")
        if code in _PERM_CODES:
            raise SourcePermissionError(f"KuCoin {code}: {msg}")
        if code in _RATE_CODES or status == 429:
            raise RateLimitError(f"KuCoin {code or 429}: {msg}")
        if status in (401, 403):
            raise AuthError(f"KuCoin HTTP {status}: {msg}")
        raise ApiError(status, code or None, msg)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        server_ms = int(Decimal(str(self._call("GET", "/api/v1/timestamp", auth=False))))
        return {"ok": True, "server_time": from_ms(server_ms).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "skew_ms": int(self.clock() * 1000) - server_ms}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        d = self._call("GET", "/api/v1/user/api-key") or {}
        perms = [p.strip() for p in str(d.get("permission", "")).split(",") if p.strip()]
        risky = [f"{p} (trade/transfer-level permission)" for p in perms if p.lower() != "general"]
        warnings: list[str] = []
        if "General" not in perms:
            warnings.append("Key lacks the General permission, which the history endpoints need.")
        if not d.get("ipWhitelist"):
            warnings.append("No IP whitelist on this key. Bind the CeeLedger server IP in API Management.")
        if d.get("expiredAt"):
            exp = from_ms(int(d["expiredAt"]))
            warnings.append(f"Key expires at {exp.strftime('%Y-%m-%d')}; create a new one before then.")
        if d.get("isMaster") is False:
            warnings.append("Sub-account key: only this sub-account's history is visible. "
                            "Create one key per sub-account.")
        if d.get("thirdPartyApp"):
            warnings.append(f"Key is linked to third-party app '{d['thirdPartyApp']}'.")
        configured = str(self.credentials.get("key_version") or "3")
        if d.get("apiVersion") is not None and str(d["apiVersion"]) != configured:
            warnings.append(f"Key version is {d['apiVersion']} but key_version={configured} was configured; "
                            f"set key_version={d['apiVersion']}.")
        return VerifyResult(
            ok=True,
            account_label=f"UID {d.get('uid', '')} ({d.get('region', '?')}, {d.get('siteType', '?')})".strip(),
            permissions_found=perms,
            risky_permissions=risky,
            warnings=warnings,
            message="Key accepted." if not risky else "Key accepted but has trade/transfer rights - replace it with a General-only key.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.TRADE:
            yield from self._fetch_trades(since, until)
        elif kind == Kind.DEPOSIT:
            yield from self._fetch_wallet(since, until, deposit=True)
        elif kind == Kind.WITHDRAWAL:
            yield from self._fetch_wallet(since, until, deposit=False)
        else:
            raise SourceError(f"kucoin does not provide {kind.value}")

    # ------------------------------------------------------------------ paging helper
    def _pages(self, path: str, params: dict, page_size: int = _FILLS_PAGE) -> Iterator[dict]:
        """Classic currentPage/pageSize/totalPage pagination."""
        page = 1
        while True:
            data = self._call("GET", path, {**params, "currentPage": page, "pageSize": page_size}) or {}
            items = data.get("items") or []
            yield from items
            total_pages = int(data.get("totalPage") or 0)
            if not items or page >= total_pages:
                return
            page += 1

    # ------------------------------------------------------------------ symbols
    def _symbols(self, since: datetime, until: datetime) -> list[str]:
        explicit = _csv(self.credentials.get("symbols"))
        if explicit:
            return explicit
        found: set[str] = set()
        currencies: set[str] = set()
        # Ledger: at most 24 h per query (docs). Best effort: trade rows carry a 'context' with the symbol.
        for start, end in iter_windows(since, until, 1):
            for row in self._pages("/api/v1/accounts/ledgers", {"startAt": to_ms(start), "endAt": to_ms(end) - 1},
                                  page_size=50):
                biz = str(row.get("bizType", "")).lower().replace("_", " ")
                if "trade" not in biz or "exchange" not in biz:
                    continue
                sym = self._symbol_from_context(row.get("context"))
                if sym:
                    found.add(sym)
                elif row.get("currency"):
                    currencies.add(str(row["currency"]).upper())
        if not found:
            for cur in sorted(currencies):
                found.update(f"{cur}-{q}" for q in _GUESS_QUOTES if cur != q)
        return sorted(found)

    @staticmethod
    def _symbol_from_context(ctx: Any) -> Optional[str]:
        # Docs only say the context of a trade row holds order id, trade id and trading pair; the exact
        # key is not shown, so accept the plausible spellings.
        if isinstance(ctx, str) and ctx.strip().startswith("{"):
            try:
                ctx = json.loads(ctx)
            except ValueError:
                return None
        if isinstance(ctx, dict):
            for k in ("symbol", "tradingPair", "pair"):
                if ctx.get(k):
                    return str(ctx[k]).upper()
        return None

    # ------------------------------------------------------------------ trades
    def _fetch_trades(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        events: dict[str, LedgerEvent] = {}
        now = datetime.fromtimestamp(self.clock(), tz=timezone.utc)
        for symbol in self._symbols(since, until):
            # classic /api/v1/fills: at most 7 days per query
            for start, end in iter_windows(since, until, _WINDOW_DAYS):
                for r in self._pages("/api/v1/fills", {"symbol": symbol, "tradeType": "TRADE",
                                                       "startAt": to_ms(start), "endAt": to_ms(end) - 1}):
                    ev = self._trade(r, symbol)
                    if ev and since <= ev.ts < until:
                        events.setdefault(ev.external_id, ev)
            # /api/v1/hf/fills: only the last 7 days are reachable; cursor paging via lastId
            hf_start = max(since, now - timedelta(days=_WINDOW_DAYS))
            if hf_start < until:
                last_id: Optional[int] = None
                while True:
                    q: dict[str, Any] = {"symbol": symbol, "limit": _HF_LIMIT,
                                         "startAt": to_ms(hf_start), "endAt": to_ms(until) - 1}
                    if last_id is not None:
                        q["lastId"] = last_id
                    data = self._call("GET", "/api/v1/hf/fills", q) or {}
                    items = data.get("items") or []
                    for r in items:
                        ev = self._trade(r, symbol)
                        if ev and since <= ev.ts < until:
                            events.setdefault(ev.external_id, ev)
                    new_last = data.get("lastId")
                    if len(items) < _HF_LIMIT or new_last is None or new_last == last_id:
                        break
                    last_id = new_last
        yield from sorted(events.values(), key=lambda e: (e.ts, e.external_id))

    def _trade(self, r: dict, symbol: str) -> Optional[LedgerEvent]:
        ts = _ms(r.get("createdAt"))
        tid = r.get("tradeId")
        if ts is None or tid in (None, ""):
            return None
        sym = str(r.get("symbol") or symbol)
        base, _, quote = sym.partition("-")
        fee = _dec(r.get("fee"))
        return LedgerEvent(
            source="kucoin", kind=Kind.TRADE, external_id=str(tid), ts=ts,
            side=Side.BUY if str(r.get("side", "")).lower() == "buy" else Side.SELL,
            base_asset=base.upper() or None, base_qty=_dec(r.get("size")),
            quote_asset=quote.upper() or None, quote_qty=_dec(r.get("funds")), price=_dec(r.get("price")),
            fee_asset=(str(r.get("feeCurrency") or "").upper() or None) if fee is not None else None, fee_qty=fee,
            payment_reference=str(r.get("orderId") or "") or None,
            raw=r,
        )

    # ------------------------------------------------------------------ deposits / withdrawals
    @staticmethod
    def _status(s: Any) -> str:
        s = str(s)
        if s == "SUCCESS":
            return "completed"
        if s in ("FAILURE", "TRM_MGT_REJECTED"):
            return "failed"
        return "pending"        # PROCESSING, REVIEW, WALLET_PROCESSING, WAIT_TRM_MGT

    def _fetch_wallet(self, since: datetime, until: datetime, deposit: bool) -> Iterator[LedgerEvent]:
        path = "/api/v1/deposits" if deposit else "/api/v1/withdrawals"
        for start, end in iter_windows(since, until, _WALLET_WINDOW_DAYS):
            # 'currency' is marked required in the docs; their own example sends it empty (= all currencies).
            rows = list(self._pages(path, {"currency": "", "startAt": to_ms(start), "endAt": to_ms(end) - 1}))
            events = []
            for r in rows:
                ev = self._wallet_event(r, deposit)
                if ev and since <= ev.ts < until:
                    events.append(ev)
            yield from sorted(events, key=lambda e: (e.ts, e.external_id))

    def _wallet_event(self, r: dict, deposit: bool) -> Optional[LedgerEvent]:
        ts = _ms(r.get("createdAt"))
        if ts is None:
            return None
        ccy = str(r.get("currency", "")).upper() or None
        # Deposits carry an 'id'. The withdrawal list example shows none, so fall back to the chain tx id,
        # then to a hash of immutable fields, to keep the id stable across syncs.
        ext = str(r.get("id") or r.get("walletTxId") or "")
        if not ext:
            raw_key = "|".join(str(r.get(k, "")) for k in ("currency", "chain", "createdAt", "amount", "address"))
            ext = "h-" + hashlib.sha1(raw_key.encode()).hexdigest()[:20]
        fee = _dec(r.get("fee"))
        return LedgerEvent(
            source="kucoin", kind=Kind.DEPOSIT if deposit else Kind.WITHDRAWAL, external_id=ext, ts=ts,
            base_asset=ccy, base_qty=_dec(r.get("amount")),
            fee_asset=ccy if fee is not None else None, fee_qty=fee,
            status=self._status(r.get("status")),
            tx_hash=r.get("walletTxId") or None, address=r.get("address") or None,
            network=(r.get("chain") or "").upper() or None,
            raw=r,
        )


CONNECTOR = KuCoinConnector
