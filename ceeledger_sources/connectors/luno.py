"""Luno read-only connector.

Docs: https://www.luno.com/en/developers/api  (OpenAPI 1.2.5, read 2026-12).
Base URL  https://api.luno.com
Auth      HTTP Basic, key id = username, key secret = password.
Limits    300 calls/minute, HTTP 429 beyond that.
Paging    listtrades: ``since``/``before`` (ms) + ``after_seq``, limit up to 1000.
          transfers : newest first, ``before`` = created_at (ms) of the last row, limit up to 1000.

Only GET requests are issued. Orders, sends, withdrawals, conversions and moves are never called.

Mapping
  /api/1/listtrades (per pair)       -> Kind.TRADE  (side from the user's own order ``type``)
  /api/exchange/1/transfers (per account)
                                     -> DEPOSIT / WITHDRAWAL (crypto), FIAT_DEPOSIT / FIAT_WITHDRAWAL
Luno symbols are normalised: XBT -> BTC (original kept in ``raw``).
"""
from __future__ import annotations

import base64
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, UnsupportedError
from ..core.http import HttpClient, HttpRequest, HttpResponse
from ..core.models import AuthField, Kind, LedgerEvent, Side, SourceInfo, VerifyResult
from ..core.signing import from_ms, to_ms

FIAT = {"NGN", "ZAR", "EUR", "GBP", "MYR", "IDR", "UGX", "AUD", "ZMW", "KES", "NAD", "SGD", "USD"}
_LIMIT = 1000
_MAX_PAGES = 5000
_SYMBOL = {"XBT": "BTC"}


def _dec(v: Any) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v).strip())
    except InvalidOperation:
        return None


def _sym(s: Any) -> str:
    s = str(s or "").upper()
    return _SYMBOL.get(s, s)


class LunoConnector(Connector):
    info = SourceInfo(
        slug="luno",
        name="Luno",
        docs_url="https://www.luno.com/en/developers/api",
        auth_fields=(
            AuthField("api_key_id", "API key ID", secret=False,
                      help="Luno > Account Hub > Security > API keys. The 'Key ID' (username)."),
            AuthField("api_key_secret", "API key secret", secret=True,
                      help="Shown once when the key is created. Used as the Basic-auth password."),
            AuthField("pairs", "Pairs filter (optional)", secret=False, required=False,
                      help="Comma-separated market ids, e.g. 'XBTNGN,ETHNGN'. Default: every market whose "
                           "base and counter assets both have a wallet on your account."),
        ),
        required_permissions=("Read-only access (View balance, View transactions, View orders, "
                              "View transfers)",),
        supports=frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL,
                            Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL}),
        p2p="none",
        ip_whitelist="optional",
        history_limits=("No history cap is documented for listtrades or transfers; trades may lag the "
                        "matching engine slightly. Staking/savings rewards, instant convert and "
                        "wallet moves are NOT imported (use the CSV statement for those)."),
        region_notes="Luno lists NGN as a supported currency and NGN_EFT as a bank method in its API docs; "
                     "confirm NGN service is live for your account.",
        status="fixture_tested",
        category="exchange",
    )
    default_base_url = "https://api.luno.com"

    def __init__(self, credentials, http: Optional[HttpClient] = None, clock=None, base_url=None):
        kwargs = {} if clock is None else {"clock": clock}
        # 300 calls/minute documented -> at least 0.2s between calls by default.
        super().__init__(credentials, http or HttpClient(min_interval=0.25), base_url=base_url, **kwargs)
        self._accounts: Optional[list[dict]] = None
        self._markets: Optional[dict[str, tuple[str, str]]] = None

    # ------------------------------------------------------------------ http plumbing
    def _auth_header(self) -> str:
        raw = f"{self.credentials.get('api_key_id', '')}:{self.credentials.get('api_key_secret', '')}"
        return "Basic " + base64.b64encode(raw.encode()).decode()

    def _get(self, path: str, params: Optional[list[tuple[str, Any]]] = None, auth: bool = True) -> Any:
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = self._auth_header()
        req = HttpRequest("GET", f"{self.base_url}{path}",
                          query=urlencode([(k, str(v)) for k, v in (params or [])]), headers=headers)
        resp: HttpResponse = self.http.send(req)
        if resp.status >= 400:
            code, msg = None, resp.text[:200]
            try:
                body = resp.json()
                if isinstance(body, dict):
                    code = body.get("error_code") or body.get("code")
                    msg = body.get("error") or body.get("message") or msg
            except ValueError:
                pass
            raise ApiError(resp.status, code, str(msg))
        return resp.json() or {}

    # ------------------------------------------------------------------ contract
    def ping(self) -> dict:
        data = self._get("/api/1/tickers", auth=False)
        return {"ok": True, "tickers": len(data.get("tickers") or [])}

    def verify(self) -> VerifyResult:
        self.require_credentials()
        try:
            data = self._get("/api/1/balance")
        except AuthError as e:
            return VerifyResult(ok=False, message=f"Luno rejected the key (revoked, wrong secret, missing "
                                                  f"'View balance' or IP not allowed): {e}")
        except ApiError as e:
            return VerifyResult(ok=False, message=str(e))
        accounts = data.get("balance") or []
        self._accounts = accounts
        assets = sorted({_sym(a.get("asset")) for a in accounts})
        return VerifyResult(
            ok=True,
            account_label=f"{len(accounts)} wallets: {', '.join(assets[:8])}",
            permissions_found=["Perm_R_Balance"],
            risky_permissions=[],
            warnings=[
                "Luno's API does not tell a client which permissions its key has, so CeeLedger cannot "
                "prove the key is read-only. Open Security > API keys and confirm only 'Read-only "
                "access' is ticked (no Create orders, Send, Withdraw or Transfer).",
                "Luno shows the secret once; if you lost it, delete the key and create a new one.",
            ],
            message="Key accepted by GET /api/1/balance (needs Perm_R_Balance).",
        )

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        self.require_credentials()
        if kind is Kind.TRADE:
            gen = self._trades(since, until)
        elif kind in (Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL):
            gen = self._transfers(kind, since, until)
        else:
            raise UnsupportedError(f"luno does not provide {kind.value}")
        seen: set[str] = set()
        for ev in gen:
            if ev is None or not (since <= ev.ts < until) or ev.external_id in seen:
                continue
            seen.add(ev.external_id)
            yield ev

    # ------------------------------------------------------------------ accounts & markets
    def _account_list(self) -> list[dict]:
        if self._accounts is None:
            self._accounts = self._get("/api/1/balance").get("balance") or []
        return self._accounts

    def _market_map(self) -> dict[str, tuple[str, str]]:
        if self._markets is None:
            data = self._get("/api/exchange/1/markets", auth=False)
            self._markets = {m["market_id"]: (m["base_currency"], m["counter_currency"])
                             for m in data.get("markets") or [] if m.get("market_id")}
        return self._markets

    def _pairs(self) -> list[str]:
        wanted = [p.strip().upper() for p in (self.credentials.get("pairs") or "").split(",") if p.strip()]
        if wanted:
            return wanted
        have = {str(a.get("asset") or "").upper() for a in self._account_list()}
        return [pid for pid, (b, c) in self._market_map().items() if b.upper() in have and c.upper() in have]

    def _split_pair(self, pair: str) -> tuple[str, str]:
        known = self._markets or {}
        if pair in known:
            return known[pair]
        for suffix in sorted(FIAT | {"USDT", "USDC", "XBT", "ETH"}, key=len, reverse=True):
            if pair.endswith(suffix) and len(pair) > len(suffix):
                return pair[: -len(suffix)], suffix
        return pair[:3], pair[3:]

    # ------------------------------------------------------------------ trades
    def _trades(self, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for pair in self._pairs():
            after_seq: Optional[int] = None
            for _ in range(_MAX_PAGES):
                params: list[tuple[str, Any]] = [("pair", pair), ("since", to_ms(since)),
                                                 ("before", to_ms(until)), ("limit", _LIMIT)]
                if after_seq is not None:
                    params.append(("after_seq", after_seq))
                rows = self._get("/api/1/listtrades", params).get("trades") or []
                for t in rows:
                    yield self._trade_event(pair, t)
                if len(rows) < _LIMIT:
                    break
                last = max(int(t.get("sequence") or 0) for t in rows)
                if after_seq is not None and last + 1 <= after_seq:
                    break
                after_seq = last + 1

    def _trade_event(self, pair: str, t: dict) -> Optional[LedgerEvent]:
        base_raw, counter_raw = self._split_pair(pair)
        base_qty = _dec(t.get("volume")) or _dec(t.get("base"))
        quote_qty = _dec(t.get("counter"))
        price = _dec(t.get("price"))
        kind_of_order = str(t.get("type") or "").upper()
        if not (base_qty and kind_of_order in ("BID", "ASK") and t.get("timestamp") is not None):
            return None
        # ``is_buy`` describes the TAKER of the trade; the user's own side is the order ``type``.
        side = Side.BUY if kind_of_order == "BID" else Side.SELL
        fee_b, fee_c = _dec(t.get("fee_base")), _dec(t.get("fee_counter"))
        if fee_b:
            fee_asset, fee_qty = _sym(base_raw), fee_b
        elif fee_c:
            fee_asset, fee_qty = _sym(counter_raw), fee_c
        else:
            fee_asset, fee_qty = None, None
        ext = str(t.get("trade_id") or f"{pair}:{t.get('sequence')}")
        return LedgerEvent(
            source="luno", kind=Kind.TRADE, external_id=ext, ts=from_ms(t["timestamp"]),
            account_id="main", side=side,
            base_asset=_sym(base_raw), base_qty=base_qty,
            quote_asset=_sym(counter_raw), quote_qty=quote_qty, price=price,
            fee_asset=fee_asset, fee_qty=fee_qty, status="completed",
            payment_reference=t.get("order_id") or None, raw={**t, "pair": pair},
        )

    # ------------------------------------------------------------------ transfers
    def _transfers(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        want_inbound = kind in (Kind.DEPOSIT, Kind.FIAT_DEPOSIT)
        want_fiat = kind in (Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL)
        since_ms = to_ms(since)
        for acct in self._account_list():
            asset_raw = str(acct.get("asset") or "").upper()
            if (asset_raw in FIAT) != want_fiat or not acct.get("account_id"):
                continue
            before = 0
            for _ in range(_MAX_PAGES):
                data = self._get("/api/exchange/1/transfers",
                                 [("account_id", acct["account_id"]), ("limit", _LIMIT), ("before", before)])
                rows = data.get("transfers") or []
                for tr in rows:
                    if bool(tr.get("inbound")) == want_inbound:
                        yield self._transfer_event(kind, acct, asset_raw, tr)
                if len(rows) < _LIMIT:
                    break
                oldest = min(int(r["created_at"]) for r in rows)
                if oldest < since_ms or (before and oldest >= before):
                    break
                before = oldest

    def _transfer_event(self, kind: Kind, acct: dict, asset_raw: str, tr: dict) -> Optional[LedgerEvent]:
        qty = _dec(tr.get("amount"))
        if qty is None or tr.get("created_at") is None or not tr.get("id"):
            return None
        fee = _dec(tr.get("fee"))
        asset = _sym(asset_raw)
        fiat = kind in (Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL)
        return LedgerEvent(
            source="luno", kind=kind, external_id=str(tr["id"]), ts=from_ms(tr["created_at"]),
            account_id=str(acct["account_id"]),
            base_asset=asset, base_qty=qty,
            quote_asset=asset if asset == "NGN" else None, quote_qty=qty if asset == "NGN" else None,
            fee_asset=asset if fee else None, fee_qty=fee if fee else None,
            status="completed",
            tx_hash=None if fiat else (tr.get("transaction_id") or None),
            raw={**tr, "asset": asset_raw},
        )


CONNECTOR = LunoConnector
