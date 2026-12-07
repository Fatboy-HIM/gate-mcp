"""Offline tests for the Bitget (classic v2) connector. Fixtures follow the field names in the official docs."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import bitget as bitget_mod
from ceeledger_sources.connectors.bitget import CONNECTOR, BitgetConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY, SECRET, PASS = "bg_TESTKEY", "TESTSECRET456", "my-passphrase"
CREDS = {"api_key": KEY, "api_secret": SECRET, "passphrase": PASS}
UTC = timezone.utc


def fx(name):
    return load_fixture("bitget", name)


def connector(handler):
    http, transport = make_client(handler)
    return BitgetConnector(CREDS, http=http, clock=lambda: FIXED_NOW), transport


def route(table):
    counters = {}

    def handler(req):
        path = req.url.split("bitget.com", 1)[1]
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


def b64_sig(secret, text):
    return base64.b64encode(hmac.new(secret.encode(), text.encode(), hashlib.sha256).digest()).decode()


@pytest.fixture
def small_pages(monkeypatch):
    monkeypatch.setattr(bitget_mod, "PAGE_LIMIT", 2)


# ------------------------------------------------------------------ contract
def test_module_exposes_connector_and_registry_finds_it():
    assert CONNECTOR is BitgetConnector
    assert registry.discover(refresh=True)["bitget"] is BitgetConnector
    i = BitgetConnector.info
    assert i.slug == "bitget" and i.status == "fixture_tested" and i.p2p == "partial"
    assert {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER} <= i.supports
    assert [f.name for f in i.auth_fields if f.secret] == ["api_secret", "passphrase"]


# ------------------------------------------------------------------ signing
def test_docs_example_prehash_layout():
    """Docs sample: timestamp=16273667805456, GET, /api/mix/v2/market/depth, query limit=20&symbol=BTCUSDT
    -> '16273667805456GET/api/mix/v2/market/depth?limit=20&symbol=BTCUSDT' (signed with HMAC-SHA256, base64)."""
    c = BitgetConnector(CREDS)
    got = c._sign("16273667805456", "GET", "/api/mix/v2/market/depth", "limit=20&symbol=BTCUSDT")
    assert got == b64_sig(SECRET, "16273667805456GET/api/mix/v2/market/depth?limit=20&symbol=BTCUSDT")


def test_empty_query_has_no_question_mark():
    c = BitgetConnector(CREDS)
    assert c._sign("1", "GET", "/api/v2/spot/account/info", "") == b64_sig(SECRET, "1GET/api/v2/spot/account/info")


def test_request_headers_and_signature_match_independent_hmac():
    c, t = connector(route({"/api/v2/spot/account/info": "account_info_readonly.json"}))
    c.verify()
    r = t.requests[0]
    ts = "1700000000123"
    assert r.method == "GET" and r.body is None
    assert r.headers["ACCESS-KEY"] == KEY
    assert r.headers["ACCESS-PASSPHRASE"] == PASS
    assert r.headers["ACCESS-TIMESTAMP"] == ts
    assert r.headers["ACCESS-SIGN"] == b64_sig(SECRET, ts + "GET" + "/api/v2/spot/account/info")
    assert r.headers["Content-Type"] == "application/json"


def test_signature_covers_exact_query_string():
    c, t = connector(route({"/api/v2/spot/trade/fills": "fills_empty.json"}))
    list(c.fetch(Kind.TRADE, dt(2023, 9, 27), dt(2023, 9, 29)))
    r = t.requests[0]
    assert r.headers["ACCESS-SIGN"] == b64_sig(SECRET, r.headers["ACCESS-TIMESTAMP"] + "GET/api/v2/spot/trade/fills?" + r.query)


# ------------------------------------------------------------------ ping / verify
def test_ping_unauthenticated_with_skew():
    c, t = connector(route({"/api/v2/public/time": "time.json"}))
    out = c.ping()
    assert out["ok"] and out["server_time"] == "2023-06-29T03:17:11Z"
    assert "ACCESS-SIGN" not in t.requests[0].headers and "ACCESS-KEY" not in t.requests[0].headers


def test_verify_read_only_key_clean():
    c, t = connector(route({"/api/v2/spot/account/info": "account_info_readonly.json"}))
    r = c.verify()
    assert r.ok and r.risky_permissions == []
    assert r.account_label == "UID 8888000111"
    assert "stor" in r.permissions_found
    assert len(t.requests) == 1                                   # exactly one call
    assert any("P2P" in w for w in r.warnings)                    # no p2pr -> CSV hint


def test_verify_flags_write_trade_and_withdraw_but_not_tax():
    c, _ = connector(route({"/api/v2/spot/account/info": "account_info_readwrite.json"}))
    r = c.verify()
    codes = {x.split(":")[0] for x in r.risky_permissions}
    assert codes == {"stow", "wtow", "wwow", "p2p"}
    assert "coor" not in codes and "taxw" not in codes
    assert "replace" in r.message.lower()


def test_verify_treats_unknown_write_code_as_risky():
    body = fx("account_info_readonly.json")
    body["data"]["authorities"] = ["stor", "zzzw"]
    c, _ = connector(lambda req: (200, body))
    assert [x.split(":")[0] for x in c.verify().risky_permissions] == ["zzzw"]


def test_verify_warns_when_no_ip_whitelist():
    c, _ = connector(route({"/api/v2/spot/account/info": "account_info_readonly_noip.json"}))
    assert any("IP" in w for w in c.verify().warnings)


# ------------------------------------------------------------------ spot fills
def test_fill_normalisation_decimal_utc_negative_fee_made_positive():
    c, _ = connector(route({}))
    rows = fx("fills_page1.json")["data"]
    ev = c._fill(rows[0])
    assert ev.kind == Kind.TRADE and ev.source == "bitget" and ev.external_id == "1095000000000000003"
    assert ev.ts == datetime.fromtimestamp(1695865232.579, tz=UTC) and ev.ts.utcoffset() == timedelta(0)
    assert ev.side == Side.BUY and (ev.base_asset, ev.quote_asset) == ("BTC", "USDT")
    assert (ev.base_qty, ev.quote_qty, ev.price) == (Decimal("0.0007"), Decimal("9.1"), Decimal("13000"))
    assert (ev.fee_asset, ev.fee_qty) == ("BTC", Decimal("0.0000007"))      # docs report fee as -0.0000007
    assert isinstance(ev.fee_qty, Decimal) and ev.raw["feeDetail"]["totalFee"] == "-0.0000007"
    assert ev.payment_reference == "1094000000000000003"
    d = ev.to_dict()
    assert d["fee_qty"] == "0.0000007" and d["ts"] == "2023-09-28T01:40:32Z"


def test_fill_timestamp_in_seconds_is_accepted():
    c, _ = connector(route({}))
    ev = c._fill(fx("fills_seconds.json")["data"][0])
    assert ev.ts == datetime.fromtimestamp(1695865232, tz=UTC)


def test_fill_fee_detail_list_shape_is_tolerated():
    c, _ = connector(route({}))
    row = dict(fx("fills_page1.json")["data"][0])
    row["feeDetail"] = [{"feeCoin": "BGB", "totalFee": "-0.5", "deduction": "yes", "totalDeductionFee": "-0.5"}]
    ev = c._fill(row)
    assert (ev.fee_asset, ev.fee_qty) == ("BGB", Decimal("0.5"))


def test_fills_id_cursor_pagination_oldest_first(small_pages):
    c, t = connector(route({"/api/v2/spot/trade/fills": ["fills_page1.json", "fills_page2.json"]}))
    evs = list(c.fetch(Kind.TRADE, dt(2023, 9, 20), dt(2023, 10, 1)))
    assert len(t.requests) == 2
    q1, q2 = parse_qs(t.requests[0].query), parse_qs(t.requests[1].query)
    assert "idLessThan" not in q1 and q1["limit"] == ["2"]
    assert q2["idLessThan"] == ["1095000000000000002"]            # smallest tradeId of page 1
    assert [e.external_id[-1] for e in evs] == ["1", "2", "3"]      # oldest first
    assert evs[1].side == Side.SELL and (evs[1].base_asset, evs[1].quote_asset) == ("USDC", "USDT")


def test_fills_stop_when_cursor_makes_no_progress(small_pages):
    c, t = connector(route({"/api/v2/spot/trade/fills": ["fills_page1.json"]}))   # same page forever
    evs = list(c.fetch(Kind.TRADE, dt(2023, 9, 20), dt(2023, 10, 1)))
    assert len(t.requests) == 2 and len(evs) == 2                 # 2nd identical page detected, deduped


def test_fills_clamped_to_90_days_and_windows_not_over_89_days():
    c, t = connector(route({"/api/v2/spot/trade/fills": "fills_empty.json"}))
    until = datetime.fromtimestamp(FIXED_NOW, tz=UTC)
    list(c.fetch(Kind.TRADE, dt(2022, 1, 1), until))
    floor_ms = int((FIXED_NOW - 90 * 86400) * 1000)
    starts = [int(parse_qs(r.query)["startTime"][0]) for r in t.requests]
    assert min(starts) >= floor_ms
    for r in t.requests:
        q = parse_qs(r.query)
        assert int(q["endTime"][0]) - int(q["startTime"][0]) <= 90 * 86400 * 1000


def test_fills_outside_range_dropped():
    c, _ = connector(route({"/api/v2/spot/trade/fills": "fills_page1.json"}))
    assert list(c.fetch(Kind.TRADE, dt(2023, 10, 5), dt(2023, 10, 6))) == []


# ------------------------------------------------------------------ deposits / withdrawals
def test_deposits_normalisation_and_paging(small_pages):
    c, t = connector(route({"/api/v2/spot/wallet/deposit-records": ["deposits_page1.json", "deposits_page2.json"]}))
    evs = list(c.fetch(Kind.DEPOSIT, dt(2023, 9, 1), dt(2023, 10, 1)))
    assert parse_qs(t.requests[1].query)["idLessThan"] == ["1111000000000000002"]
    by = {e.external_id: e for e in evs}
    done = by["1111000000000000003"]
    assert done.kind == Kind.DEPOSIT and done.status == "completed"
    assert (done.base_asset, done.base_qty, done.network) == ("USDT", Decimal("999.05"), "TRC20")
    assert done.tx_hash.startswith("04bf3f") and done.address.startswith("TDGYpm5")
    assert done.ts == datetime.fromtimestamp(1695865000, tz=UTC)
    assert by["1111000000000000002"].status == "pending"
    internal = by["1111000000000000001"]
    assert internal.tx_hash is None and internal.network is None and internal.address is None
    assert internal.counterparty == "9999000222"                   # sender UID of an internal transfer
    assert evs == sorted(evs, key=lambda e: e.ts)


def test_wallet_windows_30_days_and_required_times_sent():
    c, t = connector(route({"/api/v2/spot/wallet/deposit-records": "deposits_empty.json"}))
    list(c.fetch(Kind.DEPOSIT, dt(2023, 7, 1), dt(2023, 9, 29)))      # 90 days -> 3 windows
    assert len(t.requests) == 3
    for r in t.requests:
        q = parse_qs(r.query)
        assert "startTime" in q and "endTime" in q
        assert int(q["endTime"][0]) - int(q["startTime"][0]) <= 30 * 86400 * 1000


def test_withdrawals_normalisation():
    c, t = connector(route({"/api/v2/spot/wallet/withdrawal-records": "withdrawals_page1.json"}))
    evs = list(c.fetch(Kind.WITHDRAWAL, dt(2023, 9, 1), dt(2023, 10, 1)))
    assert [e.status for e in evs] == ["failed", "completed"]       # oldest first
    ok = evs[1]
    assert ok.kind == Kind.WITHDRAWAL and (ok.base_asset, ok.base_qty) == ("USDT", Decimal("200"))
    assert (ok.fee_asset, ok.fee_qty) == ("USDT", Decimal("1"))
    assert ok.address == "TXyz1234567890abcdefghijklmnopqrst" and ok.tx_hash == "tx-abc" and ok.network == "TRC20"
    assert evs[0].tx_hash is None


# ------------------------------------------------------------------ P2P (verified merchants only)
def test_p2p_merchant_orders_paging_and_normalisation(small_pages):
    c, t = connector(route({"/api/v2/p2p/orderList": ["p2p_page1.json", "p2p_page2.json"]}))
    evs = list(c.fetch(Kind.P2P_ORDER, dt(2023, 9, 1), dt(2023, 10, 1)))
    assert parse_qs(t.requests[1].query)["idLessThan"] == ["3333000000000000002"]   # minOrderId of page 1
    assert [e.status for e in evs] == ["pending", "cancelled", "completed"]          # Paid -> pending
    top = evs[-1]
    assert top.kind == Kind.P2P_ORDER and top.side == Side.SELL
    assert (top.base_asset, top.base_qty) == ("USDT", Decimal("100"))
    assert (top.quote_asset, top.quote_qty, top.price) == ("NGN", Decimal("150000"), Decimal("1500"))
    assert top.payment_method == "OPay" and top.payment_reference == "NO3333000000000000003"
    assert top.ts == datetime.fromtimestamp(1695865000, tz=UTC)


def test_p2p_non_merchant_gets_actionable_error_and_sync_isolates_it():
    def table(req):
        path = req.url.split("bitget.com")[1]
        if path == "/api/v2/p2p/orderList":
            return 200, fx("p2p_not_merchant.json")
        return 200, fx({"/api/v2/spot/trade/fills": "fills_empty.json",
                        "/api/v2/spot/wallet/deposit-records": "deposits_empty.json",
                        "/api/v2/spot/wallet/withdrawal-records": "withdrawals_empty.json"}[path])

    c, _ = connector(table)
    res = c.sync(dt(2023, 9, 1), dt(2023, 10, 1))
    assert set(res.errors) == {"p2p_order"}
    assert "merchant" in res.errors["p2p_order"].lower() and "csv" in res.errors["p2p_order"].lower()


# ------------------------------------------------------------------ read-only guarantee
def test_only_get_requests_are_ever_made_and_no_body():
    def table(req):
        path = req.url.split("bitget.com")[1]
        return 200, fx({
            "/api/v2/spot/trade/fills": "fills_empty.json",
            "/api/v2/spot/wallet/deposit-records": "deposits_empty.json",
            "/api/v2/spot/wallet/withdrawal-records": "withdrawals_empty.json",
            "/api/v2/p2p/orderList": "p2p_page2.json",
            "/api/v2/spot/account/info": "account_info_readonly.json",
            "/api/v2/public/time": "time.json",
        }[path])

    c, t = connector(table)
    c.ping()
    c.verify()
    c.sync(dt(2023, 9, 1), dt(2023, 11, 1))
    assert t.requests and {r.method for r in t.requests} == {"GET"}
    assert all(r.body is None for r in t.requests)
    paths = {r.url.split("bitget.com")[1] for r in t.requests}
    assert paths == {
        "/api/v2/public/time", "/api/v2/spot/account/info", "/api/v2/spot/trade/fills",
        "/api/v2/spot/wallet/deposit-records", "/api/v2/spot/wallet/withdrawal-records", "/api/v2/p2p/orderList",
    }                                                         # allow-list of read endpoints, nothing else


def test_connector_source_has_no_write_endpoints():
    import inspect
    src = inspect.getsource(bitget_mod)
    assert 'HttpRequest("GET"' in src and 'HttpRequest("POST"' not in src
    for bad in ("place-order", "cancel-order", "/wallet/withdrawal\"", "/wallet/transfer", "wallet/withdrawal-apply", "sub-transfer"):
        assert bad not in src


# ------------------------------------------------------------------ errors / secrets
@pytest.mark.parametrize("code,exc", [
    ("40009", AuthError), ("40012", AuthError), ("40008", AuthError), ("40018", AuthError), ("40037", AuthError),
    ("40014", SourcePermissionError), ("00001", ApiError), ("429", RateLimitError),
])
def test_error_codes_are_classified(code, exc):
    c, _ = connector(lambda req: (200, {"code": code, "msg": "boom", "requestTime": 1, "data": None}))
    with pytest.raises(exc):
        c.verify()


def test_timestamp_error_mentions_clock_and_ip_error_mentions_whitelist():
    c, _ = connector(lambda req: (200, {"code": "40008", "msg": "Request timestamp expired", "data": None}))
    with pytest.raises(AuthError, match="clock"):
        c.verify()
    c, _ = connector(lambda req: (200, {"code": "40018", "msg": "Invalid IP", "data": None}))
    with pytest.raises(AuthError, match="whitelist"):
        c.verify()


def test_http_429_after_retries_is_rate_limit_error():
    c, _ = connector(lambda req: (429, "Too Many Requests"))
    with pytest.raises(RateLimitError):
        c.verify()


def test_secrets_never_in_error_or_url():
    c, t = connector(lambda req: (403, "forbidden"))
    with pytest.raises(AuthError) as ei:
        c.verify()
    msg = str(ei.value)
    assert SECRET not in msg and PASS not in msg and KEY not in msg
    for r in t.requests:
        assert SECRET not in r.full_url and PASS not in r.full_url


def test_missing_passphrase_is_reported_before_any_request():
    http, t = make_client(route({}))
    c = BitgetConnector({"api_key": KEY, "api_secret": SECRET}, http=http)
    with pytest.raises(SourceError, match="passphrase"):
        c.verify()
    assert t.requests == []


# ------------------------------------------------------------------ sync
def test_sync_end_to_end_dedupes_and_sorts():
    def table(req):
        path = req.url.split("bitget.com")[1]
        return 200, fx({
            "/api/v2/spot/trade/fills": "fills_page2.json",
            "/api/v2/spot/wallet/deposit-records": "deposits_page2.json",
            "/api/v2/spot/wallet/withdrawal-records": "withdrawals_empty.json",
            "/api/v2/p2p/orderList": "p2p_page2.json",
        }[path])

    c, _ = connector(table)
    res = c.sync(dt(2023, 9, 20), dt(2023, 10, 5))
    assert res.errors == {}
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)
    assert {e.kind for e in res.events} == {Kind.TRADE, Kind.DEPOSIT, Kind.P2P_ORDER}
    assert len({e.dedupe_key for e in res.events}) == len(res.events)
