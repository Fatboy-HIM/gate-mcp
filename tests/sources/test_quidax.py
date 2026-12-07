"""Offline tests for the Quidax connector. Fixtures are shaped from docs.quidax.io example responses;
files whose name says ``inferred`` below are NOT in the docs and are hand-built (see research notes)."""
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import pytest

from ceeledger_sources.connectors import quidax
from ceeledger_sources.connectors.quidax import CONNECTOR, QuidaxConnector, _ts
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, UnsupportedError
from ceeledger_sources.core.http import HttpClient, HttpResponse
from ceeledger_sources.core.models import Kind, Side
from ceeledger_sources.core import registry

from .conftest import FIXED_NOW, load_fixture

import json

KEY = "qdx_test_secret_key_123"
SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 3, 1, tzinfo=timezone.utc)
BASE = "https://openapi.quidax.io/exchange-open-api/api/v1"


class HdrTransport:
    """Like conftest.FakeTransport but lets a handler return response headers as a 3rd element."""

    def __init__(self, handler):
        self.handler, self.requests = handler, []

    def send(self, req, timeout):
        self.requests.append(req)
        out = self.handler(req)
        status, body = out[0], out[1]
        headers = out[2] if len(out) > 2 else {}
        text = body if isinstance(body, str) else json.dumps(body)
        return HttpResponse(status, headers, text)


def make(handler, **creds):
    t = HdrTransport(handler)
    http = HttpClient(t, sleep=lambda s: None, max_retries=0)
    c = QuidaxConnector({"api_key": KEY, **creds}, http=http, clock=lambda: FIXED_NOW)
    return c, t


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def path(req):
    return urlparse(req.url).path.replace("/exchange-open-api/api/v1", "")


def router(extra=None):
    """Default routing: wallets + one fixture per endpoint. ``extra`` maps (path_suffix) -> callable."""
    extra = extra or {}

    def h(req):
        p = path(req)
        for suffix, fn in extra.items():
            if p.endswith(suffix):
                return fn(req)
        if p == "/users/me":
            return 200, load_fixture("quidax", "me.json")
        if p == "/users/me/wallets":
            return 200, load_fixture("quidax", "wallets.json")
        return 200, load_fixture("quidax", "empty.json")

    return h


# ---------------------------------------------------------------- contract / registry
def test_connector_export_and_info():
    assert CONNECTOR is QuidaxConnector
    assert CONNECTOR.info.slug == "quidax"
    assert CONNECTOR.info.status == "fixture_tested"
    assert Kind.CONVERT in CONNECTOR.info.supports and Kind.P2P_ORDER not in CONNECTOR.info.supports
    assert CONNECTOR.default_base_url == BASE


def test_registry_discovers_quidax():
    assert registry.get("quidax") is QuidaxConnector


def test_missing_credentials_raise():
    c = QuidaxConnector({}, http=HttpClient(HdrTransport(router())))
    with pytest.raises(Exception, match="missing credentials"):
        c.sync(SINCE, UNTIL)


# ---------------------------------------------------------------- auth + read-only
def test_bearer_header_and_only_get():
    c, t = make(router())
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    c.verify()
    assert t.requests
    for r in t.requests:
        assert r.method == "GET"
        assert r.body is None
        assert r.headers["Authorization"] == "Bearer " + KEY      # computed independently of the connector
        assert r.url.startswith(BASE)


def test_secret_not_in_urls_or_queries():
    c, t = make(router())
    list(c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL))
    for r in t.requests:
        assert KEY not in r.full_url


def test_no_write_paths_ever_requested():
    c, t = make(router())
    for k in sorted(c.info.supports, key=lambda k: k.value):
        list(c.fetch(k, SINCE, UNTIL))
    paths = {path(r) for r in t.requests}
    assert not any(x.endswith(("/confirm", "/refresh", "/cancel")) for x in paths)
    assert all(r.method == "GET" for r in t.requests)


# ---------------------------------------------------------------- verify
def test_verify_ok_warns_that_scope_is_unknowable():
    c, t = make(router())
    v = c.verify()
    assert v.ok and v.account_label == "testapp"
    assert v.risky_permissions == []                  # nothing "found": CLI must not hard-fail every user
    assert any("cannot prove" in w for w in v.warnings) and any("IP" in w for w in v.warnings)
    assert len(t.requests) == 1 and path(t.requests[0]) == "/users/me"


def test_verify_bad_key():
    c, _ = make(lambda r: (401, load_fixture("quidax", "error_invalid_key.json")))
    v = c.verify()
    assert not v.ok and "rejected" in v.message


def test_ping_tolerates_auth_wall():
    c, t = make(lambda r: (401, load_fixture("quidax", "error_invalid_key.json")))
    out = c.ping()
    assert out["ok"] is True
    assert "Authorization" not in t.requests[0].headers


# ---------------------------------------------------------------- trades (orders)
def test_orders_normalised_and_zero_fill_dropped():
    c, t = make(router({"/orders": lambda r: (200, load_fixture("quidax", "orders_done.json"))
                        if q(r).get("state") == "done" else (200, load_fixture("quidax", "empty.json"))}))
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert [e.external_id for e in evs] == ["b16b0fed0b0f4ca09cdb72648d839259", "c27c1fed0b0f4ca09cdb72648d83926a"]
    trx, btc = evs
    assert (trx.kind, trx.side, trx.base_asset, trx.quote_asset) == (Kind.TRADE, Side.BUY, "TRX", "USDT")
    assert trx.base_qty == Decimal("7.1347031900000000") and isinstance(trx.price, Decimal)
    assert trx.price == Decimal("0.28032")
    assert trx.quote_qty == Decimal("7.13470319") * Decimal("0.28032")
    # NGN stays on the quote side
    assert (btc.side, btc.base_asset, btc.quote_asset) == (Side.SELL, "BTC", "NGN")
    assert btc.quote_qty == Decimal("1477500")
    assert btc.ts == datetime(2026, 2, 17, 10, 0, tzinfo=timezone.utc)
    assert btc.raw["id"] == btc.external_id
    # both terminal states were queried, newest filters respected
    states = [q(r)["state"] for r in t.requests if path(r).endswith("/orders")]
    assert states == ["done", "partially_filled_before_cancelled"]


def test_orders_pagination_follows_x_next_page():
    page1 = load_fixture("quidax", "orders_done.json")
    page1["data"] = page1["data"][:1]
    page2 = load_fixture("quidax", "orders_done.json")
    page2["data"] = page2["data"][1:2]

    def orders(r):
        if q(r).get("state") != "done":
            return 200, load_fixture("quidax", "empty.json")
        if "page" not in q(r):
            return 200, page1, {"X-Next-Page": "2", "x-per-page": "100"}
        assert q(r)["page"] == "2"
        return 200, page2, {"x-next-page": ""}

    c, t = make(router({"/orders": orders}))
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert len(evs) == 2
    done_calls = [r for r in t.requests if q(r).get("state") == "done"]
    assert len(done_calls) == 2 and all(q(r)["per_page"] == "100" for r in done_calls)


def test_orders_market_filter_from_credentials():
    c, t = make(router(), markets="btcngn, usdtngn")
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    mk = sorted({q(r)["market"] for r in t.requests if path(r).endswith("/orders")})
    assert mk == ["btcngn", "usdtngn"]


def test_trade_outside_window_is_dropped():
    c, _ = make(router({"/orders": lambda r: (200, load_fixture("quidax", "orders_done.json"))
                        if q(r).get("state") == "done" else (200, load_fixture("quidax", "empty.json"))}))
    evs = list(c.fetch(Kind.TRADE, datetime(2026, 2, 17, tzinfo=timezone.utc), UNTIL))
    assert [e.base_asset for e in evs] == ["BTC"]


# ---------------------------------------------------------------- deposits
def test_crypto_deposits_cursor_pagination_and_windows():
    def deposits(r):
        qq = q(r)
        if qq["currency"] != "usdt" or qq.get("type") == "internal":
            return 200, load_fixture("quidax", "empty.json")
        if "cursor" not in qq:
            return 200, load_fixture("quidax", "deposits_usdt_page1.json"), {"x-next-page": "abc123cursor"}
        assert qq["cursor"] == "abc123cursor"
        return 200, load_fixture("quidax", "deposits_usdt_page2.json"), {}

    c, t = make(router({"/deposits": deposits}))
    evs = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert [e.external_id for e in evs] == ["a46bb02a55e54b0da91a69c3cd6b3309", "45cfe0b0c49f436c806ad764117c71c8"]
    e = evs[0]
    assert e.kind is Kind.DEPOSIT and e.base_asset == "USDT" and e.base_qty == Decimal("1")
    assert e.tx_hash.startswith("0x009f3ae5") and e.address == "0xf145464EB467582b4dE10B20edAff9F164F42d06"
    assert e.fee_qty is None and e.status == "completed"
    assert e.ts == datetime(2026, 2, 10, 11, 48, 57, tzinfo=timezone.utc)   # done_at null -> created_at
    reqs = [r for r in t.requests if path(r).endswith("/deposits") and q(r)["currency"] == "usdt" and q(r).get("type") != "internal"]
    first = q(reqs[0])
    assert first["state"] == "accepted"
    assert first["start_date"] == "2026-01-01T00:00:00Z" and first["end_date"] == "2026-03-01T00:00:00Z"
    # crypto fetch must not touch the NGN wallet
    assert not any(q(r).get("currency") == "ngn" for r in t.requests if path(r).endswith("/deposits"))


def test_long_history_split_into_windows_under_180_days():
    c, t = make(router())
    list(c.fetch(Kind.DEPOSIT, datetime(2024, 1, 1, tzinfo=timezone.utc), UNTIL))
    wins = [(q(r)["start_date"], q(r)["end_date"]) for r in t.requests
            if path(r).endswith("/deposits") and q(r)["currency"] == "btc" and q(r).get("type") != "internal"]
    assert len(wins) >= 4
    for a, b in wins:
        da = datetime.strptime(a, "%Y-%m-%dT%H:%M:%SZ")
        db = datetime.strptime(b, "%Y-%m-%dT%H:%M:%SZ")
        assert (db - da).days <= 179
    # windows are contiguous
    assert all(wins[i][1] == wins[i + 1][0] for i in range(len(wins) - 1))


def test_fiat_deposit_ngn():
    c, _ = make(router({"/deposits": lambda r: (200, load_fixture("quidax", "deposits_ngn.json"))
                        if q(r)["currency"] == "ngn" and q(r).get("type") != "internal"
                        else (200, load_fixture("quidax", "empty.json"))}))
    evs = list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    assert len(evs) == 1
    e = evs[0]
    assert e.kind is Kind.FIAT_DEPOSIT and e.base_asset == "NGN" and e.quote_asset == "NGN"
    assert e.base_qty == Decimal("150000") and e.fee_qty == Decimal("100") and e.fee_asset == "NGN"
    assert e.ts == datetime(2026, 2, 12, 9, 1, 30, tzinfo=timezone.utc)


# ---------------------------------------------------------------- withdrawals
def test_external_and_internal_withdrawals():
    def withdraws(r):
        qq = q(r)
        if qq["currency"] != "usdt":
            return 200, load_fixture("quidax", "empty.json")
        name = "withdraws_usdt_internal.json" if qq.get("type") == "internal" else "withdraws_usdt.json"
        assert qq["state"] == "done"
        return 200, load_fixture("quidax", name)

    c, _ = make(router({"/withdraws": withdraws}))
    evs = {e.external_id: e for e in c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL)}
    ext = evs["wd-9f8e7d6c5b4a39281706f5e4d3c2b1a0"]
    assert ext.kind is Kind.WITHDRAWAL and ext.base_qty == Decimal("50") and ext.fee_qty == Decimal("1")
    assert ext.fee_asset == "USDT" and ext.network == "trc20" and ext.address.startswith("TXyz")
    assert ext.tx_hash.startswith("0xabc123")
    assert ext.ts == datetime(2026, 2, 12, 8, 5, 42, tzinfo=timezone.utc)     # "Thu Feb 12 08:05:42 UTC 2026"
    internal = evs["IT-89c82dcb3930420ab09a81572985a4ab"]
    assert internal.network == "internal" and internal.address is None       # recipient e-mail stays in raw only
    assert internal.counterparty == "Qb3fwf0uk" and internal.payment_reference == "ffff"
    assert internal.raw["recipient"]["details"]["address"] == "test90999@gmail.com"


# ---------------------------------------------------------------- swaps
def test_swaps_normalise_ngn_to_quote_side_and_skip_failed():
    c, _ = make(router({"/swap_transactions": lambda r: (200, load_fixture("quidax", "swaps.json"))}))
    evs = {e.external_id: e for e in c.fetch(Kind.CONVERT, datetime(2024, 1, 1, tzinfo=timezone.utc), UNTIL)}
    assert set(evs) == {"67d4cc0b-7cfa-46fb-a3a0-b511121ac831", "e3795588-4df1-4d21-b13f-676b6e720712"}
    sell = evs["67d4cc0b-7cfa-46fb-a3a0-b511121ac831"]
    assert (sell.kind, sell.side, sell.base_asset, sell.quote_asset) == (Kind.CONVERT, Side.SELL, "USDT", "NGN")
    assert sell.base_qty == Decimal("1.0") and sell.quote_qty == Decimal("1619.82")
    assert sell.price == Decimal("1619.82")                                   # "1,619.82" parsed without float
    buy = evs["e3795588-4df1-4d21-b13f-676b6e720712"]
    assert (buy.side, buy.base_asset, buy.quote_asset) == (Side.BUY, "USDT", "NGN")
    assert buy.base_qty == Decimal("10.0") and buy.quote_qty == Decimal("16156.10")
    assert buy.price == Decimal("1615.61")


# ---------------------------------------------------------------- errors, parsing, decimals
def test_http_200_with_error_body_raises():
    c, _ = make(lambda r: (200, load_fixture("quidax", "error_date_range.json")))
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert ei.value.code == "110112" and "180 days" in ei.value.message


def test_400_raises_api_error_with_code():
    c, _ = make(lambda r: (400, load_fixture("quidax", "error_date_range.json")))
    v = c.verify()                       # verify() reports instead of raising
    assert not v.ok and "110112" in v.message
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    assert ei.value.status == 400


def test_444_is_rate_limit():
    c, _ = make(lambda r: (444, ""))
    with pytest.raises(RateLimitError):
        list(c.fetch(Kind.CONVERT, SINCE, UNTIL))


def test_401_is_auth_error_via_sync_and_other_kinds_survive():
    def h(r):
        if path(r).endswith("/swap_transactions"):
            return 401, load_fixture("quidax", "error_invalid_key.json")
        return router()(r)

    c, _ = make(h)
    res = c.sync(SINCE, UNTIL, kinds=[Kind.DEPOSIT, Kind.CONVERT])
    assert "convert" in res.errors and "401" in res.errors["convert"]
    assert "deposit" in res.coverage


def test_unsupported_kind():
    c, _ = make(router())
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))


@pytest.mark.parametrize("raw,expected", [
    ("2026-02-16T07:34:05.578Z", datetime(2026, 2, 16, 7, 34, 5, 578000, tzinfo=timezone.utc)),
    ("2021-04-09T10:48:14.000+01:00", datetime(2021, 4, 9, 9, 48, 14, tzinfo=timezone.utc)),
    ("2026-02-10T11:48:57Z", datetime(2026, 2, 10, 11, 48, 57, tzinfo=timezone.utc)),
    ("Wed Feb 11 16:41:11 UTC 2026", datetime(2026, 2, 11, 16, 41, 11, tzinfo=timezone.utc)),
])
def test_timestamp_formats(raw, expected):
    assert _ts(raw) == expected


def test_all_events_are_decimal_utc_and_serialise_as_strings():
    c, _ = make(router({
        "/orders": lambda r: (200, load_fixture("quidax", "orders_done.json")) if q(r).get("state") == "done"
        else (200, load_fixture("quidax", "empty.json")),
        "/swap_transactions": lambda r: (200, load_fixture("quidax", "swaps.json")),
    }))
    res = c.sync(datetime(2024, 1, 1, tzinfo=timezone.utc), UNTIL, kinds=[Kind.TRADE, Kind.CONVERT])
    assert res.events and not res.errors
    for e in res.events:
        assert e.ts.tzinfo is not None and e.ts.utcoffset().total_seconds() == 0
        for v in (e.base_qty, e.quote_qty, e.price):
            assert isinstance(v, Decimal)
        d = e.to_dict()
        assert isinstance(d["base_qty"], str) and "e" not in d["base_qty"].lower()
        assert not any(isinstance(x, float) for x in d.values())
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)
