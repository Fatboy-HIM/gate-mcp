"""Offline tests for the Bybit connector (fixtures shaped from the official v5 doc examples)."""
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors.bybit import CONNECTOR, BybitConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY, SECRET = "TESTKEY123", "TESTSECRET456"
CREDS = {"api_key": KEY, "api_secret": SECRET}
UTC = timezone.utc


def fx(name):
    return load_fixture("bybit", name)


def connector(handler):
    http, transport = make_client(handler)
    return BybitConnector(CREDS, http=http, clock=lambda: FIXED_NOW), transport


def route(table):
    """table: {path: fixture-name | callable(req)->(status, body) | list of fixture names (served in order)}"""
    counters = {}

    def handler(req):
        path = req.url.split("bybit.com", 1)[1]
        entry = table[path]
        if callable(entry):
            return entry(req)
        if isinstance(entry, list):
            i = counters.get(path, 0)
            counters[path] = i + 1
            return 200, fx(entry[min(i, len(entry) - 1)])
        return 200, fx(entry)

    return handler


def dt(y, m, d, h=0):
    return datetime(y, m, d, h, tzinfo=UTC)


# ------------------------------------------------------------------ contract / registry
def test_module_exposes_connector_and_registry_finds_it():
    assert CONNECTOR is BybitConnector
    assert registry.discover(refresh=True)["bybit"] is BybitConnector
    assert BybitConnector.info.status == "fixture_tested"
    assert BybitConnector.info.slug == "bybit"
    assert {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER} <= BybitConnector.info.supports
    assert BybitConnector.info.p2p == "partial"


# ------------------------------------------------------------------ signing
def test_signature_is_independent_hmac_of_ts_key_recv_query():
    c, t = connector(route({"/v5/user/query-api": "query_api_readonly.json"}))
    c.verify()
    req = t.requests[0]
    ts = str(int(FIXED_NOW * 1000))
    assert ts == "1700000000123"
    # Independent computation, straight from the docs: timestamp + apiKey + recvWindow + queryString
    expected = hmac.new(SECRET.encode(), (ts + KEY + "5000" + "").encode(), hashlib.sha256).hexdigest()
    assert req.headers["X-BAPI-SIGN"] == expected
    assert req.headers["X-BAPI-API-KEY"] == KEY
    assert req.headers["X-BAPI-TIMESTAMP"] == ts
    assert req.headers["X-BAPI-RECV-WINDOW"] == "5000"


def test_signature_covers_exact_query_string_sent_on_get():
    c, t = connector(route({"/v5/execution/list": "executions_empty.json"}))
    list(c.fetch(Kind.TRADE, dt(2022, 12, 28), dt(2022, 12, 29)))
    req = t.requests[0]
    ts = req.headers["X-BAPI-TIMESTAMP"]
    expected = hmac.new(SECRET.encode(), (ts + KEY + "5000" + req.query).encode(), hashlib.sha256).hexdigest()
    assert req.headers["X-BAPI-SIGN"] == expected
    assert "category=spot" in req.query


def test_docs_example_string_layout():
    """Docs example: '1658384314791XXXXXXXXXX5000category=option&symbol=BTC-29JUL22-25000-C'.
    The doc's example signature needs its (undisclosed) secret, so we assert the string layout only."""
    c = BybitConnector({"api_key": "XXXXXXXXXX", "api_secret": "s"})
    sig = c._sign("1658384314791", "category=option&symbol=BTC-29JUL22-25000-C")
    manual = hmac.new(b"s", b"1658384314791XXXXXXXXXX5000category=option&symbol=BTC-29JUL22-25000-C", hashlib.sha256).hexdigest()
    assert sig == manual and len(sig) == 64 and sig == sig.lower()


def test_post_signature_uses_exact_json_body():
    def h(req):
        return 200, fx("p2p_page1.json")

    c, t = connector(route({"/v5/p2p/order/simplifyList": h}))
    list(c.fetch(Kind.P2P_ORDER, dt(2025, 3, 1), dt(2025, 4, 1)))
    req = t.requests[0]
    assert req.method == "POST"
    assert req.body == '{"page":1,"size":30}'
    ts = req.headers["X-BAPI-TIMESTAMP"]
    expected = hmac.new(SECRET.encode(), (ts + KEY + "5000" + req.body).encode(), hashlib.sha256).hexdigest()
    assert req.headers["X-BAPI-SIGN"] == expected
    assert req.headers["Content-Type"] == "application/json"


# ------------------------------------------------------------------ ping / verify
def test_ping_is_unauthenticated_and_reports_skew():
    c, t = connector(route({"/v5/market/time": "time.json"}))
    out = c.ping()
    assert out["ok"] is True
    assert out["server_time"] == "2023-07-06T10:30:03Z"
    assert "X-BAPI-SIGN" not in t.requests[0].headers


def test_ping_works_without_credentials():
    http, t = make_client(route({"/v5/market/time": "time.json"}))
    BybitConnector({}, http=http).ping()
    assert t.requests[0].headers.get("X-BAPI-API-KEY") is None


def test_verify_read_only_key_has_no_risky_permissions():
    c, _ = connector(route({"/v5/user/query-api": "query_api_readonly.json"}))
    r = c.verify()
    assert r.ok and r.risky_permissions == []
    assert r.account_label == "UID 1448939"
    assert "readOnly=1" in r.permissions_found and "Spot:SpotTrade" in r.permissions_found


def test_verify_flags_read_write_key_and_withdraw():
    c, _ = connector(route({"/v5/user/query-api": "query_api_readwrite.json"}))
    r = c.verify()
    assert r.ok
    joined = " | ".join(r.risky_permissions)
    assert "read_write_key" in joined
    assert "Wallet:Withdraw" in r.risky_permissions
    assert "Spot:SpotTrade" in r.risky_permissions
    assert "Replace it" in r.message or "replace it" in r.message


def test_verify_warns_no_ip_and_no_p2p_permission():
    c, _ = connector(route({"/v5/user/query-api": "query_api_readonly_noip.json"}))
    r = c.verify()
    text = " ".join(r.warnings)
    assert "No IP address" in text and "P2P" in text
    assert r.risky_permissions == []


def test_verify_makes_exactly_one_get():
    c, t = connector(route({"/v5/user/query-api": "query_api_readonly.json"}))
    c.verify()
    assert [(r.method, r.url.split(".com")[1]) for r in t.requests] == [("GET", "/v5/user/query-api")]


# ------------------------------------------------------------------ trades
def test_trade_normalisation_decimal_utc_ids_raw():
    c, _ = connector(route({"/v5/execution/list": "executions_empty.json"}))
    ev = c._trade(fx("executions_page1.json")["result"]["list"][0])
    assert ev.kind == Kind.TRADE and ev.source == "bybit"
    assert ev.external_id == "e0cbe81d-0f18-5866-9415-cf319b5dab3b"
    assert ev.ts == datetime(2022, 12, 29, 2, 58, 42, 429000, tzinfo=UTC) and ev.ts.utcoffset() == timedelta(0)
    assert ev.side == Side.BUY
    assert (ev.base_asset, ev.quote_asset) == ("USDC", "USDT")
    assert ev.base_qty == Decimal("100.5") and ev.price == Decimal("1.0002")
    assert ev.quote_qty == Decimal("100.5") * Decimal("1.0002")
    assert isinstance(ev.base_qty, Decimal) and isinstance(ev.fee_qty, Decimal)
    assert (ev.fee_asset, ev.fee_qty) == ("USDC", Decimal("0.1005"))
    assert ev.raw["orderId"] == "8c065341-7b52-4ca9-ac2c-37e31ac55c94"
    d = ev.to_dict()
    assert d["base_qty"] == "100.5" and d["ts"] == "2022-12-29T02:58:42Z"


def test_spot_fee_currency_fallback_follows_docs_instruction():
    c, _ = connector(route({}))
    sell_maker = fx("executions_page1.json")["result"]["list"][1]      # feeCurrency "" , Sell, maker, rate>0
    ev = c._trade(sell_maker)
    assert ev.side == Side.SELL and ev.fee_asset == "USDT"          # positive rate, Sell -> quote currency


def test_trades_cursor_pagination_and_cursor_not_double_encoded():
    pages = ["executions_page1.json", "executions_page2.json"]
    c, t = connector(route({"/v5/execution/list": pages}))
    evs = list(c.fetch(Kind.TRADE, dt(2022, 12, 28), dt(2022, 12, 30)))
    assert len(t.requests) == 2
    assert "cursor" not in t.requests[0].query
    # server cursor '132766%3A2%2C132766%3A2' is sent back verbatim (single-encoded) ...
    assert t.requests[1].query.endswith("cursor=132766%3A2%2C132766%3A2")
    # ... and the signature covers exactly that query
    r = t.requests[1]
    ts = r.headers["X-BAPI-TIMESTAMP"]
    assert r.headers["X-BAPI-SIGN"] == hmac.new(SECRET.encode(), (ts + KEY + "5000" + r.query).encode(), hashlib.sha256).hexdigest()
    assert [e.external_id[:2] for e in evs] == ["b2", "a1", "e0"]     # oldest first


def test_trade_windows_are_at_most_7_days_and_contiguous():
    c, t = connector(route({"/v5/execution/list": "executions_empty.json"}))
    since, until = dt(2022, 12, 1), dt(2022, 12, 16)      # 15 days -> 3 windows
    list(c.fetch(Kind.TRADE, since, until))
    assert len(t.requests) == 3
    spans = []
    for r in t.requests:
        q = parse_qs(r.query)
        s, e = int(q["startTime"][0]), int(q["endTime"][0])
        assert e - s <= 7 * 86400 * 1000
        assert q["category"] == ["spot"] and q["limit"] == ["100"]
        spans.append((s, e))
    assert spans[0][0] == int(since.timestamp() * 1000)
    assert spans[-1][1] == int(until.timestamp() * 1000) - 1
    for (_, e1), (s2, _) in zip(spans, spans[1:]):
        assert s2 - e1 == 1                                  # no gap, no overlap


def test_trades_outside_requested_range_are_dropped():
    c, _ = connector(route({"/v5/execution/list": "executions_page2.json"}))
    # fixture trade is at 2022-12-28T05:20Z; ask for a range after it
    assert list(c.fetch(Kind.TRADE, dt(2022, 12, 29), dt(2022, 12, 30))) == []


# ------------------------------------------------------------------ deposits
def test_deposit_normalisation_and_status_mapping():
    pages = ["deposits_page1.json", "deposits_page2.json"]
    c, t = connector(route({"/v5/asset/deposit/query-record": pages}))
    evs = list(c.fetch(Kind.DEPOSIT, dt(2025, 3, 1), dt(2025, 3, 28)))
    by_id = {e.external_id: e for e in evs}
    done = by_id["160237231"]
    assert done.kind == Kind.DEPOSIT and done.status == "completed"
    assert done.base_asset == "USDT" and done.base_qty == Decimal("999.0496")
    assert done.network == "TRX" and done.address.startswith("TDGYpm5")
    assert done.tx_hash == "04bf3fbad2fc85b107a42cfdc5ff83110092b606ca754efa0f032f8b94b3262e"
    assert done.ts == datetime.fromtimestamp(1742728163, tz=UTC)
    assert by_id["160237000"].status == "pending"            # status 2 (processing), no successAt yet
    assert by_id["160236000"].status == "cancelled"          # 70011 rolled back
    # cursor taken from nextPageCursor and base64 '=' padding is encoded consistently with the signature
    assert "cursor=eyJtaW5JRCI6MTYwMjM3MjMxLCJtYXhJRCI6MTYwMjM3MjMxfQ%3D%3D" in t.requests[1].query


def test_deposit_windows_under_30_days_and_limit_50():
    c, t = connector(route({"/v5/asset/deposit/query-record": "deposits_empty.json"}))
    list(c.fetch(Kind.DEPOSIT, dt(2025, 1, 1), dt(2025, 4, 1)))          # 90 days
    assert len(t.requests) == 4
    for r in t.requests:
        q = parse_qs(r.query)
        assert int(q["endTime"][0]) - int(q["startTime"][0]) < 30 * 86400 * 1000
        assert q["limit"] == ["50"]


# ------------------------------------------------------------------ withdrawals
def test_withdrawal_normalisation():
    c, t = connector(route({"/v5/asset/withdraw/query-record": "withdrawals_page1.json"}))
    evs = list(c.fetch(Kind.WITHDRAWAL, dt(2025, 3, 20), dt(2025, 3, 28)))
    assert [e.external_id for e in evs] == ["131600000", "131603458", "131629076"]       # oldest first
    usdc = evs[2]
    assert usdc.kind == Kind.WITHDRAWAL and usdc.status == "completed"
    assert (usdc.base_asset, usdc.base_qty, usdc.fee_asset, usdc.fee_qty) == ("USDC", Decimal("41.43008"), "USDC", Decimal("5"))
    assert usdc.network == "ETH" and usdc.address == "0xE3De6d711e0951d34777b5Cd93c827F822ee8514"
    assert usdc.ts == datetime.fromtimestamp(1742738305, tz=UTC)
    assert evs[0].status == "cancelled" and evs[0].tx_hash is None
    assert parse_qs(t.requests[0].query)["withdrawType"] == ["2"]         # on-chain + off-chain


# ------------------------------------------------------------------ P2P (advertiser-only)
def test_p2p_pagination_normalisation_and_time_filter():
    c, t = connector(route({"/v5/p2p/order/simplifyList": ["p2p_page1.json", "p2p_page2.json"]}))
    evs = list(c.fetch(Kind.P2P_ORDER, dt(2025, 3, 12), dt(2025, 3, 13)))     # drops the 11 Mar and 10 Mar orders
    assert [json.loads(r.body)["page"] for r in t.requests] == [1, 2]
    assert [e.external_id for e in evs] == ["1899742990873296896"]
    e = evs[0]
    assert e.kind == Kind.P2P_ORDER and e.side == Side.SELL and e.status == "completed"
    assert (e.base_asset, e.base_qty) == ("USDT", Decimal("68.3333"))
    assert (e.quote_asset, e.quote_qty, e.price) == ("NGN", Decimal("102500.000"), Decimal("1500.000"))
    assert e.counterparty == "AdaOkafor" and e.payment_reference == e.external_id
    assert e.ts == datetime.fromtimestamp(1741769000, tz=UTC)


def test_p2p_status_mapping():
    m = BybitConnector._p2p_status
    assert [m(s) for s in (50, 40, 80, 70, 10, 20, 30, 100)] == [
        "completed", "cancelled", "cancelled", "failed", "pending", "pending", "pending", "pending"]


def test_p2p_non_advertiser_error_is_actionable_and_isolated_in_sync():
    def table(req):
        path = req.url.split("bybit.com")[1]
        if path == "/v5/p2p/order/simplifyList":
            return 200, fx("p2p_not_advertiser.json")
        return 200, fx({"/v5/execution/list": "executions_empty.json",
                        "/v5/asset/deposit/query-record": "deposits_empty.json",
                        "/v5/asset/withdraw/query-record": "withdrawals_empty.json"}[path])

    c, _ = connector(table)
    res = c.sync(dt(2025, 3, 1), dt(2025, 3, 2))
    assert "advertiser" in res.errors["p2p_order"].lower() and "csv" in res.errors["p2p_order"].lower()
    assert set(res.errors) == {"p2p_order"}                 # other kinds unaffected
    assert set(res.coverage) == {"trade", "deposit", "withdrawal", "p2p_order"}


# ------------------------------------------------------------------ read-only guarantee
def test_only_get_requests_except_whitelisted_p2p_list_post():
    def table(req):
        path = req.url.split("bybit.com")[1]
        return 200, fx({
            "/v5/execution/list": "executions_empty.json",
            "/v5/asset/deposit/query-record": "deposits_empty.json",
            "/v5/asset/withdraw/query-record": "withdrawals_empty.json",
            "/v5/p2p/order/simplifyList": "p2p_page2.json",
            "/v5/user/query-api": "query_api_readonly.json",
            "/v5/market/time": "time.json",
        }[path])

    c, t = connector(table)
    c.ping()
    c.verify()
    c.sync(dt(2025, 3, 1), dt(2025, 3, 20))
    methods = {(r.method, r.url.split("bybit.com")[1]) for r in t.requests}
    posts = {p for m, p in methods if m != "GET"}
    assert posts == {"/v5/p2p/order/simplifyList"}          # documented read-only list call, nothing else
    assert all(m in ("GET", "POST") for m, _ in methods)
    forbidden = ("create", "cancel", "amend", "withdraw/create", "transfer", "order/create")
    assert not any(any(f in p for f in forbidden) for _, p in methods)


@pytest.mark.parametrize("method,path", [
    ("POST", "/v5/order/create"), ("POST", "/v5/asset/withdraw/create"), ("POST", "/v5/asset/transfer/inter-transfer"),
    ("POST", "/v5/order/cancel"), ("DELETE", "/v5/order/cancel-all"), ("PUT", "/v5/user/update-api"),
])
def test_write_endpoints_are_refused_before_any_request(method, path):
    c, t = connector(route({}))
    with pytest.raises(SourceError, match="read-only"):
        c._call(method, path, body={"x": 1})
    assert t.requests == []


# ------------------------------------------------------------------ errors / secrets
@pytest.mark.parametrize("code,exc", [
    (10004, AuthError), (10003, AuthError), (10010, AuthError), (10002, AuthError),
    (10005, SourcePermissionError), (10006, RateLimitError), (110001, ApiError),
])
def test_error_codes_are_classified(code, exc):
    c, _ = connector(lambda req: (200, {"retCode": code, "retMsg": "boom", "result": {}}))
    with pytest.raises(exc):
        c.verify()


def test_http_403_is_auth_error_and_secret_never_in_message():
    c, _ = connector(lambda req: (403, "access too frequent"))
    with pytest.raises(AuthError) as ei:
        c.verify()
    assert SECRET not in str(ei.value) and KEY not in str(ei.value)


def test_missing_credentials_raise_clean_error():
    http, t = make_client(route({}))
    c = BybitConnector({"api_key": KEY}, http=http)
    with pytest.raises(SourceError, match="api_secret"):
        c.verify()
    assert t.requests == []


def test_secret_not_in_any_request_url_or_body():
    c, t = connector(route({"/v5/execution/list": "executions_empty.json"}))
    list(c.fetch(Kind.TRADE, dt(2022, 12, 28), dt(2022, 12, 29)))
    for r in t.requests:
        assert SECRET not in r.full_url and SECRET not in (r.body or "") and SECRET not in json.dumps(r.headers)


# ------------------------------------------------------------------ sync end-to-end
def test_sync_dedupes_and_sorts_across_kinds():
    def table(req):
        path = req.url.split("bybit.com")[1]
        return 200, fx({
            "/v5/execution/list": "executions_page2.json",
            "/v5/asset/deposit/query-record": "deposits_empty.json",
            "/v5/asset/withdraw/query-record": "withdrawals_empty.json",
            "/v5/p2p/order/simplifyList": "p2p_page2.json",
        }[path])

    c, _ = connector(table)
    # the same execution is returned by every 7-day window that overlaps nothing -> only 1 survives
    res = c.sync(dt(2022, 12, 26), dt(2023, 1, 5), kinds=[Kind.TRADE])
    assert [e.kind for e in res.events] == [Kind.TRADE]
    assert res.coverage["trade"]["first"].startswith("2022-12-28")
    assert res.errors == {}
