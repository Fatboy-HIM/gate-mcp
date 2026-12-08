"""Offline tests for the KuCoin connector (fixtures shaped from the official docs' example responses)."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, unquote

import pytest

from ceeledger_sources.connectors import kucoin as kc_mod
from ceeledger_sources.connectors.kucoin import CONNECTOR, KuCoinConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY, SECRET, PASS = "68d4a2645abc", "TESTSECRET", "my pass phrase"
CREDS = {"api_key": KEY, "api_secret": SECRET, "passphrase": PASS}
UTC = timezone.utc


def fx(name):
    return load_fixture("kucoin", name)


def connector(handler, creds=CREDS, clock=lambda: FIXED_NOW):
    http, transport = make_client(handler)
    return KuCoinConnector(creds, http=http, clock=clock), transport


def route(table):
    counters = {}

    def handler(req):
        path = req.url.split("kucoin.com", 1)[1]
        entry = table[path]
        if callable(entry):
            return entry(req)
        if isinstance(entry, list):
            i = counters.get(path, 0)
            counters[path] = i + 1
            return 200, fx(entry[min(i, len(entry) - 1)])
        return 200, fx(entry)

    return handler


def windowed(name):
    """Serve a fixture's items the way the real API does: only those inside startAt/endAt."""
    def handler(req):
        q = parse_qs(req.query, keep_blank_values=True)
        lo, hi = int(q["startAt"][0]), int(q["endAt"][0])
        body = json.loads(json.dumps(fx(name)))
        body["data"]["items"] = [i for i in body["data"]["items"] if lo <= i["createdAt"] <= hi]
        return 200, body
    return handler


def dt(y, m, d, h=0):
    return datetime(y, m, d, h, tzinfo=UTC)


def b64_hmac(secret, msg):
    return base64.b64encode(hmac.new(secret.encode(), msg.encode(), hashlib.sha256).digest()).decode()


# ------------------------------------------------------------------ contract
def test_module_exposes_connector_and_registry_finds_it():
    assert CONNECTOR is KuCoinConnector
    assert registry.discover(refresh=True)["kucoin"] is KuCoinConnector
    assert KuCoinConnector.info.status == "fixture_tested" and KuCoinConnector.info.slug == "kucoin"
    assert KuCoinConnector.info.supports == frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL})
    assert KuCoinConnector.info.p2p == "none"
    assert [f.name for f in KuCoinConnector.info.auth_fields if f.required] == ["api_key", "api_secret", "passphrase"]


# ------------------------------------------------------------------ signing
def test_headers_and_signature_computed_independently():
    c, t = connector(route({"/api/v1/user/api-key": "apikey_general.json"}))
    c.verify()
    h = t.requests[0].headers
    ts = str(int(FIXED_NOW * 1000))
    assert ts == "1700000000123"
    assert h["KC-API-KEY"] == KEY and h["KC-API-TIMESTAMP"] == ts and h["KC-API-KEY-VERSION"] == "3"
    # docs: base64(HMAC_SHA256(secret, timestamp + METHOD + endpoint + body))
    assert h["KC-API-SIGN"] == b64_hmac(SECRET, ts + "GET" + "/api/v1/user/api-key" + "")
    # docs: passphrase is itself base64(HMAC_SHA256(secret, passphrase))
    assert h["KC-API-PASSPHRASE"] == b64_hmac(SECRET, PASS)
    assert h["KC-API-PASSPHRASE"] != PASS
    assert h["Content-Type"] == "application/json"


def test_signature_covers_unencoded_query_exactly_as_sent():
    c, t = connector(route({"/api/v1/fills": "fills_empty.json", "/api/v1/hf/fills": "hf_fills_empty.json"}),
                     {**CREDS, "symbols": "BTC-USDT"})
    list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 3)))
    req = t.requests[0]
    assert req.url.endswith("/api/v1/fills") and req.query
    ts = str(int(FIXED_NOW * 1000))
    assert req.headers["KC-API-SIGN"] == b64_hmac(SECRET, ts + "GET" + "/api/v1/fills?" + unquote(req.query))
    assert "symbol=BTC-USDT" in req.query


def test_key_version_header_is_configurable():
    c, t = connector(route({"/api/v1/user/api-key": "apikey_sub_expiring.json"}), {**CREDS, "key_version": "2"})
    c.verify()
    assert t.requests[0].headers["KC-API-KEY-VERSION"] == "2"


# ------------------------------------------------------------------ read-only guarantee
def test_only_get_requests_and_writes_refused():
    table = {"/api/v1/timestamp": "timestamp.json", "/api/v1/user/api-key": "apikey_general.json",
             "/api/v1/fills": "fills_empty.json", "/api/v1/hf/fills": "hf_fills_empty.json",
             "/api/v1/deposits": "deposits_empty.json", "/api/v1/withdrawals": "deposits_empty.json"}
    c, t = connector(route(table), {**CREDS, "symbols": "BTC-USDT"})
    c.ping(); c.verify()
    assert not c.sync(dt(2023, 11, 1), dt(2023, 11, 3)).errors
    assert t.requests and {r.method for r in t.requests} == {"GET"}
    n = len(t.requests)
    for m, p in [("POST", "/api/v1/orders"), ("DELETE", "/api/v1/orders/1"), ("POST", "/api/v3/withdrawals"),
                 ("POST", "/api/v2/accounts/inner-transfer")]:
        with pytest.raises(SourceError, match="read-only"):
            c._call(m, p)
    assert len(t.requests) == n


def test_module_has_no_write_endpoint_paths():
    src = open(kc_mod.__file__).read()
    for bad in ("/api/v1/orders", "/api/v3/withdrawals", "inner-transfer", "/api/v3/hf/margin", "flex-transfer"):
        assert bad not in src


# ------------------------------------------------------------------ ping / verify / errors
def test_ping_unsigned():
    c, t = connector(route({"/api/v1/timestamp": "timestamp.json"}))
    out = c.ping()
    assert out["ok"] and out["server_time"] == "2024-10-16T17:44:52Z"
    assert "KC-API-SIGN" not in t.requests[0].headers


def test_verify_general_only_key_ok():
    c, _ = connector(route({"/api/v1/user/api-key": "apikey_general.json"}))
    r = c.verify()
    assert r.ok and r.permissions_found == ["General"] and r.risky_permissions == []
    assert "165000215" in r.account_label and "NG" in r.account_label
    assert not r.warnings


def test_verify_docs_example_key_flags_trade_and_transfer_rights():
    c, _ = connector(route({"/api/v1/user/api-key": "apikey_docs_example.json"}))
    r = c.verify()
    risky = " ".join(r.risky_permissions)
    for p in ("Spot", "Margin", "Futures", "Earn", "InnerTransfer", "Unified"):
        assert p in risky
    assert "General" not in risky
    assert any("IP whitelist" in w for w in r.warnings)
    assert "replace" in r.message.lower()


def test_verify_sub_account_expiry_and_version_warnings():
    c, _ = connector(route({"/api/v1/user/api-key": "apikey_sub_expiring.json"}))
    r = c.verify()
    text = " ".join(r.warnings)
    assert "Sub-account" in text and "expires at 2030-01-01" in text and "third-party" in text
    assert "key_version=2" in text and "IP whitelist" in text


@pytest.mark.parametrize("fixture,status,exc,needle", [
    ("error_400006.json", 400, AuthError, "whitelist"),
    ("error_400005.json", 400, AuthError, "400005"),
    ("error_400004.json", 400, AuthError, "passphrase"),
    ("error_400007.json", 400, SourcePermissionError, "400007"),
    ("error_400007.json", 403, SourcePermissionError, "400007"),   # code wins over the HTTP 403 mapping
])
def test_error_codes_are_classified(fixture, status, exc, needle):
    c, _ = connector(route({"/api/v1/user/api-key": lambda r: (status, fx(fixture))}))
    with pytest.raises(exc, match=needle):
        c.verify()


def test_http_403_with_ip_code_is_actionable():
    c, _ = connector(route({"/api/v1/user/api-key": lambda r: (403, fx("error_400006.json"))}))
    with pytest.raises(AuthError, match="whitelist"):
        c.verify()


def test_rate_limit_code_and_http_200_error_body():
    c, _ = connector(route({"/api/v1/deposits": lambda r: (200, fx("error_429.json"))}))
    with pytest.raises(RateLimitError):
        list(c.fetch(Kind.DEPOSIT, dt(2023, 11, 1), dt(2023, 11, 2)))
    c2, _ = connector(route({"/api/v1/deposits": lambda r: (400, {"code": "400100", "msg": "Parameter Error"})}))
    with pytest.raises(ApiError, match="Parameter Error"):
        list(c2.fetch(Kind.DEPOSIT, dt(2023, 11, 1), dt(2023, 11, 2)))


def test_missing_passphrase_rejected_before_network():
    c, t = connector(route({}), {"api_key": KEY, "api_secret": SECRET})
    with pytest.raises(SourceError, match="passphrase"):
        c.verify()
    assert t.requests == []


# ------------------------------------------------------------------ trades
SYMS = {**CREDS, "symbols": "DOGE-USDT"}


def test_classic_fill_normalisation_from_docs_example():
    c, _ = connector(route({"/api/v1/fills": "fills_old.json", "/api/v1/hf/fills": "hf_fills_empty.json"}), SYMS)
    [e] = list(c.fetch(Kind.TRADE, dt(2024, 11, 26), dt(2024, 11, 27)))
    assert e.kind is Kind.TRADE and e.source == "kucoin" and e.external_id == "10862827223795713"
    assert e.side is Side.BUY and e.base_asset == "DOGE" and e.quote_asset == "USDT"
    assert e.base_qty == Decimal("10") and e.price == Decimal("0.40739") and e.quote_qty == Decimal("4.0739")
    assert e.fee_qty == Decimal("0.0040739") and e.fee_asset == "USDT"
    assert e.payment_reference == "6745698ef4f1200007c561a8"
    assert e.ts == datetime(2024, 11, 26, 6, 24, 14, 928000, tzinfo=UTC)
    assert isinstance(e.base_qty, Decimal) and e.raw["liquidity"] == "taker"


def test_hf_fill_normalisation_from_docs_example_and_dedupe_with_classic():
    now = datetime(2024, 10, 23, tzinfo=UTC).timestamp()
    same = {"/api/v1/fills": lambda r: (200, {"code": "200000", "data": {"currentPage": 1, "totalPage": 1, "items": [
        {**fx("hf_fills_doc_example.json")["data"]["items"][0]}]}}),
        "/api/v1/hf/fills": "hf_fills_doc_example.json"}
    c, t = connector(route(same), {**CREDS, "symbols": "BTC-USDT"}, clock=lambda: now)
    res = c.sync(dt(2024, 10, 20), dt(2024, 10, 23), [Kind.TRADE])
    assert not res.errors
    [e] = res.events                                   # same tradeId from both endpoints -> one event
    assert e.external_id == "11029373945659392" and e.base_asset == "BTC" and e.price == Decimal("67717.6")
    assert e.quote_qty == Decimal("0.677176") and e.fee_asset == "USDT"
    paths = [r.url.split("kucoin.com")[1] for r in t.requests]
    assert "/api/v1/hf/fills" in paths and "/api/v1/fills" in paths


def test_hf_fills_not_queried_for_ranges_older_than_7_days():
    c, t = connector(route({"/api/v1/fills": "fills_empty.json", "/api/v1/hf/fills": "hf_fills_empty.json"}),
                     {**CREDS, "symbols": "BTC-USDT"})          # clock = 2023-11-14
    list(c.fetch(Kind.TRADE, dt(2023, 1, 1), dt(2023, 1, 20)))
    assert all("/hf/" not in r.url for r in t.requests)


def test_hf_fills_cursor_pagination(monkeypatch):
    monkeypatch.setattr(kc_mod, "_HF_LIMIT", 1)
    base = fx("hf_fills_doc_example.json")["data"]["items"][0]
    pages = [
        {"code": "200000", "data": {"items": [{**base, "tradeId": 1}], "lastId": 111}},
        {"code": "200000", "data": {"items": [{**base, "tradeId": 2, "createdAt": base["createdAt"] + 1}], "lastId": 111}},
    ]
    seen = []

    def hf(req):
        q = parse_qs(req.query)
        seen.append(q.get("lastId"))
        return 200, pages[len(seen) - 1]

    now = datetime(2024, 10, 23, tzinfo=UTC).timestamp()
    c, _ = connector(route({"/api/v1/fills": "fills_empty.json", "/api/v1/hf/fills": hf}),
                     {**CREDS, "symbols": "BTC-USDT"}, clock=lambda: now)
    evs = list(c.fetch(Kind.TRADE, dt(2024, 10, 20), dt(2024, 10, 23)))
    assert [e.external_id for e in evs] == ["1", "2"]
    assert seen == [None, ["111"]]                    # stops when lastId stops moving


def test_classic_fills_page_pagination():
    c, t = connector(route({"/api/v1/fills": ["fills_page1.json", "fills_page2.json"],
                            "/api/v1/hf/fills": "hf_fills_empty.json"}), SYMS)
    evs = list(c.fetch(Kind.TRADE, dt(2024, 11, 26), dt(2024, 11, 27)))
    assert [e.external_id for e in evs] == ["1", "2"] and [e.side for e in evs] == [Side.BUY, Side.SELL]
    pages = [parse_qs(r.query)["currentPage"][0] for r in t.requests if r.url.endswith("/api/v1/fills")]
    assert pages == ["1", "2"]


def test_fills_use_windows_of_at_most_7_days():
    c, t = connector(route({"/api/v1/fills": "fills_empty.json", "/api/v1/hf/fills": "hf_fills_empty.json"}), SYMS)
    list(c.fetch(Kind.TRADE, dt(2023, 1, 1), dt(2023, 1, 20)))      # 19 days -> 3 windows
    qs = [parse_qs(r.query) for r in t.requests]
    assert len(qs) == 3
    prev = None
    for q in qs:
        s, e = int(q["startAt"][0]), int(q["endAt"][0])
        assert e - s < 7 * 86400 * 1000
        if prev is not None:
            assert s == prev + 1
        prev = e
    assert prev == int(dt(2023, 1, 20).timestamp() * 1000) - 1
    assert all(q["tradeType"] == ["TRADE"] and q["symbol"] == ["DOGE-USDT"] for q in qs)


def test_symbol_discovery_from_ledger_context_one_call_per_24h_window():
    seen = []

    def ledger(req):
        q = parse_qs(req.query)
        seen.append((int(q["startAt"][0]), int(q["endAt"][0])))
        return 200, fx("ledger_with_context.json") if len(seen) == 1 else fx("ledger_no_symbol.json")

    c, t = connector(route({"/api/v1/accounts/ledgers": ledger, "/api/v1/fills": "fills_old.json",
                            "/api/v1/hf/fills": "hf_fills_empty.json"}))
    evs = list(c.fetch(Kind.TRADE, dt(2024, 11, 25), dt(2024, 11, 27)))   # 2 days -> 2 ledger windows
    assert len(seen) == 2 and all(e - s < 86400 * 1000 for s, e in seen)
    # window 1 gave symbol DOGE-USDT from context; window 2 only a currency (ignored because a symbol was found)
    fills_q = [parse_qs(r.query) for r in t.requests if r.url.endswith("/api/v1/fills")]
    assert {q["symbol"][0] for q in fills_q} == {"DOGE-USDT"}
    assert [e.external_id for e in evs] == ["10862827223795713"]


def test_symbol_discovery_falls_back_to_currency_guesses_when_context_has_no_symbol():
    c, t = connector(route({"/api/v1/accounts/ledgers": "ledger_no_symbol.json", "/api/v1/fills": "fills_empty.json",
                            "/api/v1/hf/fills": "hf_fills_empty.json"}))
    list(c.fetch(Kind.TRADE, dt(2024, 11, 26), dt(2024, 11, 27)))
    syms = {parse_qs(r.query)["symbol"][0] for r in t.requests if r.url.endswith("/api/v1/fills")}
    assert syms == {"DOGE-USDT", "DOGE-USDC"}


def test_trades_outside_range_dropped():
    c, _ = connector(route({"/api/v1/fills": "fills_old.json", "/api/v1/hf/fills": "hf_fills_empty.json"}), SYMS)
    assert list(c.fetch(Kind.TRADE, dt(2024, 1, 1), dt(2024, 1, 2))) == []


# ------------------------------------------------------------------ deposits / withdrawals
def test_deposit_normalisation_from_docs_example():
    c, t = connector(route({"/api/v1/deposits": "deposits.json"}))
    evs = {e.external_id: e for e in c.fetch(Kind.DEPOSIT, dt(2025, 12, 1), dt(2025, 12, 31))}
    assert set(evs) == {"69425929fc86870007ecd8b1", "69425356fc8d21000734603a", "69425356fc8d21000734603b"}
    e = evs["69425356fc8d21000734603a"]
    assert e.kind is Kind.DEPOSIT and e.status == "completed"
    assert e.base_asset == "USDT" and e.base_qty == Decimal("1.50000000") and e.network == "TRX"
    assert e.tx_hash.startswith("53c3c6c9") and e.ts == datetime(2025, 12, 17, 6, 53, 10, tzinfo=UTC)
    assert evs["69425929fc86870007ecd8b1"].tx_hash is None            # internal transfer
    assert evs["69425356fc8d21000734603b"].status == "pending"
    q = parse_qs(t.requests[0].query, keep_blank_values=True)
    assert q["currency"] == [""] and q["pageSize"] == ["500"] and q["currentPage"] == ["1"]


def test_withdrawal_normalisation_and_stable_fallback_ids():
    def run():
        c, _ = connector(route({"/api/v1/withdrawals": windowed("withdrawals.json")}))
        return list(c.fetch(Kind.WITHDRAWAL, dt(2024, 7, 1), dt(2024, 11, 1)))

    a, b = run(), run()
    assert [e.external_id for e in a] == [e.external_id for e in b]       # no 'id' in docs example -> hash is stable
    assert len({e.external_id for e in a}) == 3
    by = {e.base_qty: e for e in a}
    assert by[Decimal("5")].status == "failed" and by[Decimal("5")].fee_qty == Decimal("1")
    assert by[Decimal("5")].external_id == "w-3" and by[Decimal("5")].tx_hash == "0xfe"
    inner = by[Decimal("1.00000000")]
    assert inner.kind is Kind.WITHDRAWAL and inner.status == "completed" and inner.network is None
    assert inner.address == "a435*****@gmail.com" and inner.fee_asset == "USDT"
    assert a == sorted(a, key=lambda e: e.ts)


def test_wallet_pagination_by_total_page_and_30_day_windows():
    def handler(req):
        q = parse_qs(req.query, keep_blank_values=True)
        page = int(q["currentPage"][0])
        base = int(q["startAt"][0])
        return 200, {"code": "200000", "data": {"currentPage": page, "pageSize": 500, "totalNum": 2, "totalPage": 2,
                     "items": [{"id": f"{base}-{page}", "currency": "USDT", "chain": "trx", "status": "SUCCESS",
                                "address": "a", "amount": "1", "fee": "0", "walletTxId": None, "createdAt": base + page}]}}

    c, t = connector(route({"/api/v1/deposits": handler}))
    evs = list(c.fetch(Kind.DEPOSIT, dt(2023, 1, 1), dt(2023, 3, 20)))       # 78 days -> 3 windows x 2 pages
    assert len(t.requests) == 6 and len(evs) == 6
    for r in t.requests:
        q = parse_qs(r.query, keep_blank_values=True)
        assert int(q["endAt"][0]) - int(q["startAt"][0]) < 30 * 86400 * 1000


def test_sync_isolates_a_failing_kind_and_keeps_decimals():
    table = {"/api/v1/fills": "fills_old.json", "/api/v1/hf/fills": "hf_fills_empty.json",
             "/api/v1/deposits": lambda r: (400, fx("error_400007.json")), "/api/v1/withdrawals": "withdrawals.json"}
    c, _ = connector(route(table), SYMS)
    res = c.sync(dt(2024, 7, 1), dt(2024, 12, 1))
    assert "deposit" in res.errors and "400007" in res.errors["deposit"]
    assert {e.kind for e in res.events} == {Kind.TRADE, Kind.WITHDRAWAL}
    assert all(isinstance(e.base_qty, Decimal) for e in res.events)
    assert all(e.to_dict()["ts"].endswith("Z") for e in res.events)
