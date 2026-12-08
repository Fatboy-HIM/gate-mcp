"""OKX (v5 REST) read-only connector.

Docs used (read 2026-12-07, https://www.okx.com/docs-v5/en/):
  * REST auth / signing       #overview-rest-authentication       (OK-ACCESS-KEY/SIGN/TIMESTAMP/PASSPHRASE)
  * Server time               GET /api/v5/public/time
  * Account configuration     GET /api/v5/account/config           (``perm`` = read_only,trade,withdraw)
  * Fills, last 3 months      GET /api/v5/trade/fills-history      (instType required, page by billId)
  * Deposit history           GET /api/v5/asset/deposit-history
  * Withdrawal history        GET /api/v5/asset/withdrawal-history
  * Convert history           GET /api/v5/asset/convert/history
  * Fiat deposit / withdrawal GET /api/v5/fiat/deposit-order-history, /api/v5/fiat/withdrawal-order-history
  * Error codes              #error-code-rest-api

OKX P2P: the P2P API exists but is limited to Super/Diamond merchants by application and its docs are
not public, so P2P is NOT implemented (``p2p="none"``). Import the P2P CSV export instead.

READ-ONLY GUARANTEE: ``_get`` is the only transport helper and it only issues GET.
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
from ..core.signing import from_ms, hmac_b64, iso_ms_z, to_ms

PAGE_LIMIT = 100  # documented maximum for every endpoint used here

_AUTH_CODES = {"50100", "50101", "50102", "50103", "50104", "50105", "50106", "50107", "50110",
               "50111", "50112", "50113", "50114", "50121", "50035", "50119"}
_PERM_CODES = {"50030", "50120", "50123"}
_RATE_CODES = {"50011", "50013"}

_INST_TYPES = ("SPOT", "MARGIN")   # derivatives are out of scope for CeeLedger bookkeeping

# deposit-history ``state``: 1 credited, 2 successful -> money is in the account
_DEP_DONE = {"1", "2"}
# withdrawal-history ``state``
_WD_DONE = {"2"}
_WD_FAILED = {"-1"}
_WD_CANCELLED = {"-2"}


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def _ms(v: Any) -> Optional[datetime]:
    if v in (None, "", "0"):
        return None
    try:
        return from_ms(int(v))
    except (ValueError, OverflowError):
        return None


def _network(chain: str, ccy: str) -> Optional[str]:
    """OKX chain names look like ``USDT-TRC20`` / ``ETH-Ethereum``."""
    if not chain:
        return None
    prefix = ccy + "-"
    return chain[len(prefix):] if chain.startswith(prefix) else chain


def _min_numeric(rows: list[dict], key: str) -> Optional[str]:
    ids = [str(r[key]) for r in rows if r.get(key) not in (None, "")]
    if not ids:
        return None
    return str(min(int(i) for i in ids)) if all(i.isdigit() for i in ids) else ids[-1]


class OkxConnector(Connector):
    info = SourceInfo(
        slug="okx",
        name="OKX",
        docs_url="https://www.okx.com/docs-v5/en/",
        auth_fields=(
            AuthField("api_key", "API key"),
            AuthField("api_secret", "Secret key", secret=True),
            AuthField("passphrase", "API passphrase", secret=True,
                      help="The passphrase YOU typed when creating the key. OKX cannot recover it."),
        ),
        required_permissions=("Permission: Read (do NOT tick Trade or Withdraw)",),
        supports=frozenset({Kind.TRADE, Kind.CONVERT, Kind.DEPOSIT, Kind.WITHDRAWAL,
                            Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL}),
        p2p="none",
        ip_whitelist="optional",
        history_limits=(
            "Spot/margin fills: last 3 months only (OKX limit; older data needs the website export). "
            "Deposits, withdrawals, convert and fiat orders: no lookback cap stated in the docs. "
            "P2P: no public user-level API (Super/Diamond merchants only, by application) - import the P2P CSV."
        ),
        region_notes=("Uses https://openapi.okx.com. A key is tied to the OKX site it was created on; keys from "
                      "regional sites (EEA, US) may need a different base URL (error 50101). Fiat endpoints only "
                      "cover currencies/regions OKX lists (e.g. TRY, BRL, EUR); NGN is not documented."),
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://openapi.okx.com"

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = None,  # type: ignore[assignment]
        base_url: Optional[str] = None,
    ) -> None:
        import time as _time

        # Slowest limit used: fills-history 10 req / 2 s -> 0.25 s spacing is safe for all endpoints.
        super().__init__(credentials, http or HttpClient(min_interval=0.25), clock or _time.time, base_url)

    # ------------------------------------------------------------------ transport
    def _sign(self, ts: str, method: str, request_path: str, body: str = "") -> str:
        """base64(HMAC_SHA256(secret, timestamp + METHOD + requestPath(+?query) + body))."""
        return hmac_b64(self.credentials["api_secret"], ts + method.upper() + request_path + body)

    def _get(self, path: str, params: Optional[dict] = None, auth: bool = True) -> Any:
        query = urlencode({k: v for k, v in (params or {}).items() if v is not None})
        request_path = path + (f"?{query}" if query else "")
        headers = {"Content-Type": "application/json"}
        if auth:
            self.require_credentials()
            ts = iso_ms_z(self.clock())
            headers.update({
                "OK-ACCESS-KEY": self.credentials["api_key"],
                "OK-ACCESS-SIGN": self._sign(ts, "GET", request_path),
                "OK-ACCESS-TIMESTAMP": ts,
                "OK-ACCESS-PASSPHRASE": self.credentials["passphrase"],
            })
        resp = self.http.send(HttpRequest("GET", self.base_url + path, query, headers, None))
        try:
            data = json.loads(resp.text) if resp.text else {}
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON response: {resp.text[:120]!r}")
        if not isinstance(data, dict):
            raise ApiError(resp.status, None, "unexpected response shape")
        code = str(data.get("code", "0"))
        if code != "0":
            self._raise(code, str(data.get("msg", "")), resp.status)
        return data.get("data")

    @staticmethod
    def _raise(code: str, msg: str, status: int) -> None:
        if code in ("50102", "50112"):
            raise AuthError(f"OKX {code}: {msg}. Check this machine's clock (must be within 30 s of OKX).")
        if code in ("50110", "50121"):
            raise AuthError(f"OKX {code}: {msg}. The server IP is not in the key's IP whitelist.")
        if code == "50101":
            raise AuthError(f"OKX {code}: {msg}. The key belongs to a different OKX site; set the matching base URL.")
        if code in _AUTH_CODES:
            raise AuthError(f"OKX {code}: {msg}")
        if code in _PERM_CODES:
            raise SourcePermissionError(f"OKX {code}: {msg}")
        if code in _RATE_CODES:
            raise RateLimitError(f"OKX {code}: {msg}")
        raise ApiError(status, code, msg)

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        d = (self._get("/api/v5/public/time", auth=False) or [{}])[0]
        server_ms = int(d.get("ts", 0))
        return {"ok": True, "server_time": from_ms(server_ms).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "skew_ms": int(self.clock() * 1000) - server_ms}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        rows = self._get("/api/v5/account/config") or [{}]
        d = rows[0]
        perms = [p.strip() for p in str(d.get("perm", "")).split(",") if p.strip()]
        risky = []
        if "trade" in perms:
            risky.append("trade: can place and cancel orders and move funds between accounts")
        if "withdraw" in perms:
            risky.append("withdraw: can send crypto out of the account")
        risky += [f"{p}: unrecognised permission" for p in perms if p not in ("read_only", "trade", "withdraw")]
        warnings: list[str] = []
        if not d.get("ip"):
            warnings.append("No IP whitelist on this key. Bind the CeeLedger server IP in OKX API settings.")
        if "read_only" not in perms:
            warnings.append("Key does not report the Read permission; history endpoints will be refused.")
        uid, main = str(d.get("uid", "")), str(d.get("mainUid", ""))
        label = f"UID {uid}" + (" (sub-account)" if uid and main and uid != main else "")
        if d.get("label"):
            label += f" [{d['label']}]"
        return VerifyResult(
            ok=True, account_label=label.strip(), permissions_found=sorted(perms),
            risky_permissions=risky, warnings=warnings,
            message="Key accepted." if not risky else
            "Key accepted but has trade/withdraw rights - replace it with a Read-only key.",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind == Kind.TRADE:
            yield from self._fetch_fills(since, until)
        elif kind == Kind.CONVERT:
            yield from self._fetch_ts_paged("/api/v5/asset/convert/history", "ts", self._convert, since, until)
        elif kind == Kind.DEPOSIT:
            yield from self._fetch_ts_paged("/api/v5/asset/deposit-history", "ts", self._deposit, since, until)
        elif kind == Kind.WITHDRAWAL:
            yield from self._fetch_ts_paged("/api/v5/asset/withdrawal-history", "ts", self._withdrawal, since, until)
        elif kind == Kind.FIAT_DEPOSIT:
            yield from self._fetch_fiat("/api/v5/fiat/deposit-order-history", Kind.FIAT_DEPOSIT, since, until)
        elif kind == Kind.FIAT_WITHDRAWAL:
            yield from self._fetch_fiat("/api/v5/fiat/withdrawal-order-history", Kind.FIAT_WITHDRAWAL, since, until)
        else:
            raise SourceError(f"okx does not provide {kind.value}")

    # ------------------------------------------------------------------ fills
    def _fetch_fills(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        # Docs: fills-history only returns the last 3 months. 90 days (+1h margin) is the conservative floor.
        floor = datetime.fromtimestamp(self.clock(), tz=timezone.utc) - timedelta(days=90) + timedelta(hours=1)
        since = max(since, floor)
        if since >= until:
            return
        seen: set[str] = set()
        out: list[LedgerEvent] = []
        for inst_type in _INST_TYPES:
            cursor: Optional[str] = None
            for _ in range(10_000):
                params = {"instType": inst_type, "begin": to_ms(since), "end": to_ms(until),
                          "limit": PAGE_LIMIT, "after": cursor}
                rows = self._get("/api/v5/trade/fills-history", params) or []
                for r in rows:
                    ev = self._fill(r)
                    if ev and ev.external_id not in seen and since <= ev.ts < until:
                        seen.add(ev.external_id)
                        out.append(ev)
                nxt = _min_numeric(rows, "billId")
                if len(rows) < PAGE_LIMIT or nxt is None or nxt == cursor:
                    break
                cursor = nxt
        yield from sorted(out, key=lambda e: (e.ts, e.external_id))

    def _fill(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ms(r.get("fillTime")) or _ms(r.get("ts"))
        inst = str(r.get("instId", ""))
        px, sz = _dec(r.get("fillPx")), _dec(r.get("fillSz"))
        if ts is None or "-" not in inst or px is None or sz is None:
            return None
        base, quote = inst.split("-", 1)
        ext = str(r.get("billId") or f"{inst}:{r.get('tradeId', '')}")
        fee = _dec(r.get("fee"))
        return LedgerEvent(
            source="okx", kind=Kind.TRADE, external_id=ext, ts=ts,
            side=Side.BUY if r.get("side") == "buy" else Side.SELL,
            base_asset=base, base_qty=sz, quote_asset=quote, quote_qty=px * sz, price=px,
            fee_asset=r.get("feeCcy") or None,
            # OKX reports charges as negative numbers and rebates as positive; we store charges as positive.
            fee_qty=(-fee if fee is not None else None),
            tx_hash=None, raw=r,
        )

    # ------------------------------------------------------------------ ts-cursor endpoints
    def _fetch_ts_paged(self, path: str, ts_key: str, convert: Callable[[dict], Optional[LedgerEvent]],
                        since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        """Walk newest -> oldest with ``after=<oldest ts so far>`` (records earlier than ts).

        Only ``after`` is sent: the docs list error 50039 ("before isn't supported for timestamp pagination").
        """
        since_ms, until_ms = to_ms(since), to_ms(until)
        cursor = until_ms
        seen: set[str] = set()
        out: list[LedgerEvent] = []
        for _ in range(10_000):
            rows = self._get(path, {"after": cursor, "limit": PAGE_LIMIT}) or []
            for r in rows:
                ev = convert(r)
                if ev and ev.external_id not in seen and since <= ev.ts < until:
                    seen.add(ev.external_id)
                    out.append(ev)
            stamps = [int(r[ts_key]) for r in rows if str(r.get(ts_key, "")).isdigit()]
            if len(rows) < PAGE_LIMIT or not stamps:
                break
            oldest = min(stamps)
            if oldest <= since_ms or oldest >= cursor:
                break
            # records sharing the boundary millisecond are re-requested next page and de-duplicated by id
            cursor = oldest
        yield from sorted(out, key=lambda e: (e.ts, e.external_id))

    def _deposit(self, r: dict) -> Optional[LedgerEvent]:
        ts, amt = _ms(r.get("ts")), _dec(r.get("amt"))
        if ts is None or amt is None or not r.get("depId"):
            return None
        state = str(r.get("state", ""))
        ccy = str(r.get("ccy", "")).upper()
        return LedgerEvent(
            source="okx", kind=Kind.DEPOSIT, external_id=str(r["depId"]), ts=ts,
            base_asset=ccy, base_qty=amt,
            status="completed" if state in _DEP_DONE else "pending",
            tx_hash=r.get("txId") or None, address=r.get("to") or None,
            network=_network(str(r.get("chain", "")), ccy), raw=r,
        )

    def _withdrawal(self, r: dict) -> Optional[LedgerEvent]:
        ts, amt = _ms(r.get("ts")), _dec(r.get("amt"))
        if ts is None or amt is None or not r.get("wdId"):
            return None
        state = str(r.get("state", ""))
        ccy = str(r.get("ccy", "")).upper()
        status = ("completed" if state in _WD_DONE else "failed" if state in _WD_FAILED
                  else "cancelled" if state in _WD_CANCELLED else "pending")
        return LedgerEvent(
            source="okx", kind=Kind.WITHDRAWAL, external_id=str(r["wdId"]), ts=ts,
            base_asset=ccy, base_qty=amt,
            fee_asset=(r.get("feeCcy") or None), fee_qty=_dec(r.get("fee")),
            status=status, tx_hash=r.get("txId") or None, address=r.get("to") or None,
            network=_network(str(r.get("chain", "")), ccy), raw=r,
        )

    def _convert(self, r: dict) -> Optional[LedgerEvent]:
        ts = _ms(r.get("ts"))
        base_qty, quote_qty, px = _dec(r.get("fillBaseSz")), _dec(r.get("fillQuoteSz")), _dec(r.get("fillPx"))
        if ts is None or not r.get("tradeId"):
            return None
        state = str(r.get("state", ""))
        return LedgerEvent(
            source="okx", kind=Kind.CONVERT, external_id=str(r["tradeId"]), ts=ts,
            side=Side.BUY if r.get("side") == "buy" else Side.SELL,
            base_asset=r.get("baseCcy") or None, base_qty=base_qty,
            quote_asset=r.get("quoteCcy") or None, quote_qty=quote_qty, price=px,
            status="completed" if state == "fullyFilled" else "failed" if state == "rejected" else "pending",
            raw=r,
        )

    # ------------------------------------------------------------------ fiat orders
    def _fetch_fiat(self, path: str, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        """The fiat endpoints document ``after``/``before`` as an inclusive begin/end timestamp pair and do not
        state the sort order, so pages are never cursor-walked: a full page (100) is answered by bisecting the
        window until every sub-window fits in one page. De-duplicated by ordId."""
        seen: set[str] = set()
        out: list[LedgerEvent] = []

        def run(lo: int, hi: int, depth: int) -> None:   # inclusive ms bounds
            rows = self._get(path, {"after": lo, "before": hi, "limit": PAGE_LIMIT}) or []
            if len(rows) >= PAGE_LIMIT and hi > lo and depth < 40:
                mid = (lo + hi) // 2
                run(lo, mid, depth + 1)
                run(mid + 1, hi, depth + 1)
                return
            for r in rows:
                ev = self._fiat(r, kind)
                if ev and ev.external_id not in seen and since <= ev.ts < until:
                    seen.add(ev.external_id)
                    out.append(ev)

        if since < until:
            run(to_ms(since), to_ms(until) - 1, 0)
        yield from sorted(out, key=lambda e: (e.ts, e.external_id))

    @staticmethod
    def _fiat(r: dict, kind: Kind) -> Optional[LedgerEvent]:
        ts, amt = _ms(r.get("cTime")), _dec(r.get("amt"))
        if ts is None or amt is None or not r.get("ordId"):
            return None
        state = str(r.get("state", ""))
        status = {"completed": "completed", "failed": "failed", "canceled": "cancelled"}.get(state, "pending")
        ccy = str(r.get("ccy", "")).upper()
        fee = _dec(r.get("fee"))
        return LedgerEvent(
            source="okx", kind=kind, external_id=str(r["ordId"]), ts=ts,
            base_asset=ccy, base_qty=amt, fee_asset=ccy if fee is not None else None, fee_qty=fee,
            status=status, payment_method=r.get("paymentMethod") or None,
            payment_reference=str(r["ordId"]), raw=r,
        )


CONNECTOR = OkxConnector
