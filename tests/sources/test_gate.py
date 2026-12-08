"""Offline tests for the Gate.io connector (fixtures shaped from the official APIv4 doc examples)."""
import hashlib
import hmac
import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import gate as gate_mod
from ceeledger_sources.connectors.gate import CONNECTOR, GateConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY, SECRET = "c5dcfbf1f3a7aaaabbbbcccc", "TESTSECRET"
CREDS = {"api_key": KEY, "api_secret": SECRET}
UTC = timezone.utc
PREFIX = "/api/v4"


def fx(name):
    return load_fixture("gate", name)


def connector(handler, creds=CREDS):
    http, transport = make_client(handler)
    return GateConnector(creds, http=http, clock=lambda: FIXED_NOW), transport


def route(table):
    """table: {path: fixture-name | callable(req)->(status, body) | list of fixture names (served in order)}"""
    counters = {}

    def handler(req):
        path = req.url.split("/api/v4", 1)[1]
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


def sign_independently(secret, method, path, query, body, ts):
    body_hash = hashlib.sha512(body.encode()).hexdigest()
    msg = f"{method}\n{path}\n{query}\n{body_hash}\n{ts}"
    return hmac.new(secret.encode(), msg.encode(), hashlib.sha512).hexdigest()


# ------------------------------------------------------------------ contract / registry
def test_module_exposes_connector_and_registry_finds_it():
    assert CONNECTOR is GateConnector
    assert registry.discover(refresh=True)["gate"] is GateConnector
    assert GateConnector.info.status == "fixture_tested"
    assert GateConnector.info.slug == "gate"
    assert {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER} <= GateConnector.info.supports
    assert GateConnector.info.p2p == "partial"
    assert [f.name for f in GateConnector.info.auth_fields if f.required] == ["api_key", "api_secret"]


# ------------------------------------------------------------------ signing
def test_sign_matches_docs_example_get():
    """Docs example 1: key 'key' / secret 'secret', ts 1541993715, GET /api/v4/futures/orders."""
    c = GateConnector({"api_key": "key", "api_secret": "secret"})
    docs_sig = ("55f84ea195d6fe57ce62464daaa7c3c02fa9d1dde954e4c898289c9a2407a3d6"
                "fb3faf24deff16790d726b66ac9f74526668b13bd01029199cc4fcc522418b8a")
    got = c._sign("GET", "/api/v4/futures/orders", "contract=BTC_USD&status=finished&limit=50", "", "1541993715")
    assert got == docs_sig
    assert got == sign_independently("secret", "GET", "/api/v4/futures/orders",
                                     "contract=BTC_USD&status=finished&limit=50", "", "1541993715")


def test_sign_matches_docs_example_post_with_body():
    c = GateConnector({"api_key": "key", "api_secret": "secret"})
    body = '{"contract":"BTC_USD","type":"limit","size":100,"price":6800,"time_in_force":"gtc"}'
    assert hashlib.sha512(body.encode()).hexdigest().startswith("ad3c169203dc3026558f01b4df307641")
    docs_sig = ("eae42da914a590ddf727473aff25fc87d50b64783941061f47a3fdb92742541f"
                "c4c2c14017581b4199a1418d54471c269c03a38d788d802e2c306c37636389f0")
    assert c._sign("POST", "/api/v4/futures/orders", "", body, "1541993715") == docs_sig


def test_request_headers_and_signature_with_fixed_clock():
    c, t = connector(route({"/account/main_keys": "main_keys_readonly.json"}))
    c.verify()
    req = t.requests[0]
    ts = str(int(FIXED_NOW))
    assert ts == "1700000000"
    assert req.method == "GET"
    assert req.headers["KEY"] == KEY and req.headers["Timestamp"] == ts
    assert req.headers["SIGN"] == sign_independently(SECRET, "GET", PREFIX + "/account/main_keys", "", "", ts)


def test_signature_covers_exact_query_string_sent():
    c, t = connector(route({"/spot/my_trades": "trades_empty.json"}))
    list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 2)))
    req = t.requests[0]
    assert req.query  # query is part of the signature, never re-encoded
    assert req.headers["SIGN"] == sign_independently(SECRET, "GET", PREFIX + "/spot/my_trades", req.query, "", "1700000000")
    q = parse_qs(req.query)
    assert q["from"] == [str(int(dt(2023, 11, 1).timestamp()))]
    assert q["to"] == [str(int(dt(2023, 11, 2).timestamp()) - 1)]


def test_post_signature_covers_exact_body_sent():
    c, t = connector(route({"/p2p/merchant/transaction/get_completed_transaction_list": "p2p_empty.json"}),
                     {**CREDS, "p2p_crypto": "USDT", "p2p_fiat": "NGN"})
    list(c.fetch(Kind.P2P_ORDER, dt(2023, 11, 1), dt(2023, 11, 2)))
    req = t.requests[0]
    assert req.method == "POST" and req.body
    assert req.headers["SIGN"] == sign_independently(
        SECRET, "POST", PREFIX + "/p2p/merchant/transaction/get_completed_transaction_list", "", req.body, "1700000000")
    sent = json.loads(req.body)
    assert sent["crypto_currency"] == "USDT" and sent["fiat_currency"] == "NGN"
    assert sent["start_time"] == int(dt(2023, 11, 1).timestamp())


# ------------------------------------------------------------------ read-only guarantee
def test_only_get_requests_except_the_p2p_history_list():
    table = {
        "/spot/my_trades": "trades_empty.json",
        "/wallet/deposits": "deposits.json",
        "/wallet/withdrawals": "withdrawals_flat.json",
        "/p2p/merchant/transaction/get_completed_transaction_list": "p2p_empty.json",
        "/account/main_keys": "main_keys_readonly.json",
        "/spot/time": "time.json",
    }
    c, t = connector(route(table))
    c.ping()
    c.verify()
    res = c.sync(dt(2023, 11, 1), dt(2023, 11, 4))
    assert not res.errors
    for req in t.requests:
        if req.method != "GET":
            assert req.method == "POST"
            assert req.url.endswith("/p2p/merchant/transaction/get_completed_transaction_list")


@pytest.mark.parametrize("method,path", [
    ("POST", "/spot/orders"), ("DELETE", "/spot/orders"), ("POST", "/withdrawals"),
    ("POST", "/wallet/transfers"), ("PUT", "/spot/orders/1"), ("POST", "/p2p/merchant/transaction/cancel"),
])
def test_write_calls_are_refused_before_any_network_io(method, path):
    c, t = connector(route({}))
    with pytest.raises(SourceError, match="read-only"):
        c._call(method, path)
    assert t.requests == []


def test_module_contains_no_write_endpoints():
    src = open(gate_mod.__file__).read()
    for forbidden in ('"/spot/orders"', '"/withdrawals"', "/wallet/transfers", "sub_account_transfers", "/cancel"):
        assert forbidden not in src.replace(
            "No order, cancel, transfer or withdrawal endpoint", "")


# ------------------------------------------------------------------ ping / verify
def test_ping_is_unsigned():
    c, t = connector(route({"/spot/time": "time.json"}))
    out = c.ping()
    assert out["ok"] and out["server_time"] == "2020-08-10T02:26:23Z"
    assert "SIGN" not in t.requests[0].headers and "KEY" not in t.requests[0].headers
    assert t.requests[0].url == "https://api.gateio.ws/api/v4/spot/time"


def test_verify_read_only_key_matched_by_masked_prefix():
    c, _ = connector(route({"/account/main_keys": "main_keys_readonly.json"}))
    r = c.verify()
    assert r.ok and r.risky_permissions == []
    assert r.account_label == "UID 1667201533"
    assert "spot:read" in r.permissions_found and "wallet:read" in r.permissions_found
    assert not any("IP whitelist" in w for w in r.warnings)


def test_verify_flags_read_write_permissions_as_risky():
    c, _ = connector(route({"/account/main_keys": "main_keys_readwrite.json"}))
    r = c.verify()
    assert r.ok
    assert "account:read-write" in r.risky_permissions and "spot:read-write" in r.risky_permissions
    assert "wallet:read-write" not in r.risky_permissions
    assert any("IP whitelist" in w for w in r.warnings)
    assert "replace" in r.message.lower()


def test_verify_key_not_in_list_falls_back_to_detail_with_warning():
    c, t = connector(route({"/account/main_keys": "main_keys_nomatch.json", "/account/detail": "account_detail.json"}))
    r = c.verify()
    assert r.ok and r.permissions_found == ["permissions_unknown"]
    assert any("not found" in w for w in r.warnings)
    assert [q.url.split("/api/v4")[1] for q in t.requests] == ["/account/main_keys", "/account/detail"]


def test_verify_main_keys_forbidden_falls_back_to_detail():
    c, _ = connector(route({"/account/main_keys": lambda r: (403, fx("error_forbidden.json")),
                            "/account/detail": "account_detail.json"}))
    r = c.verify()
    assert r.ok and any("Could not read" in w for w in r.warnings)


def test_verify_invalid_key_raises_auth_error():
    c, _ = connector(route({"/account/main_keys": lambda r: (401, fx("error_invalid_key.json")),
                            "/account/detail": lambda r: (401, fx("error_invalid_key.json"))}))
    with pytest.raises(AuthError, match="INVALID_KEY"):
        c.verify()


def test_ip_forbidden_gives_actionable_message():
    c, _ = connector(route({"/spot/my_trades": lambda r: (403, fx("error_ip_forbidden.json"))}))
    with pytest.raises(AuthError, match="whitelist"):
        list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 2)))


def test_forbidden_label_is_permission_error_and_rate_limit_maps():
    c, _ = connector(route({"/wallet/deposits": lambda r: (400, fx("error_forbidden.json"))}))
    with pytest.raises(SourcePermissionError):
        list(c.fetch(Kind.DEPOSIT, dt(2023, 11, 1), dt(2023, 11, 2)))
    c2, _ = connector(route({"/wallet/deposits": lambda r: (429, {"label": "TOO_MANY_REQUESTS", "message": "slow"})}))
    with pytest.raises(RateLimitError):
        list(c2.fetch(Kind.DEPOSIT, dt(2023, 11, 1), dt(2023, 11, 2)))


def test_missing_credentials_rejected_before_network():
    c, t = connector(route({}), creds={})
    with pytest.raises(SourceError, match="missing credentials"):
        c.verify()
    assert t.requests == []


# ------------------------------------------------------------------ trades
def test_trade_normalisation_from_docs_example():
    c, _ = connector(route({"/spot/my_trades": "trades_doc_example.json"}))
    [e] = list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 2)))
    assert e.kind is Kind.TRADE and e.source == "gate" and e.external_id == "1232893232"
    assert e.side is Side.BUY and e.base_asset == "BTC"
    assert e.quote_asset == "USDC"                    # trade_quote wins over the pair suffix
    assert e.base_qty == Decimal("0.15") and e.price == Decimal("0.03")
    assert e.quote_qty == Decimal("0.0045")           # 'deal'
    assert e.fee_qty == Decimal("0.0005") and e.fee_asset == "ETH"
    assert e.payment_reference == "4128442423"
    assert isinstance(e.base_qty, Decimal) and e.ts.tzinfo is not None
    assert e.ts == dt(2023, 11, 1, 1)           # create_time_ms, sub-ms fraction truncated
    assert e.raw["role"] == "maker"
    assert e.to_dict()["base_qty"] == "0.15"


def test_trade_quote_qty_falls_back_to_amount_times_price_and_gt_fee():
    c, _ = connector(route({"/spot/my_trades": "trades_page2.json"}))
    [e] = list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 2)))
    assert e.side is Side.SELL and e.base_asset == "GT" and e.quote_asset == "USDT"
    assert e.quote_qty == Decimal("1.0")              # 2 * 0.5, Decimal arithmetic
    assert e.fee_asset == "GT" and e.fee_qty == Decimal("0.12")


def test_trades_page_pagination(monkeypatch):
    monkeypatch.setattr(gate_mod, "_TRADES_LIMIT", 3)
    c, t = connector(route({"/spot/my_trades": ["trades_page1.json", "trades_page2.json"]}))
    evs = list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 2)))
    assert [e.external_id for e in evs] == ["1000", "1001", "1002", "2000"]
    pages = [parse_qs(r.query)["page"][0] for r in t.requests]
    assert pages == ["1", "2"]
    assert all(parse_qs(r.query)["limit"] == ["3"] for r in t.requests)


def test_trades_never_exceed_30_day_windows():
    c, t = connector(route({"/spot/my_trades": "trades_empty.json"}))
    list(c.fetch(Kind.TRADE, dt(2023, 1, 1), dt(2023, 4, 1)))   # 90 days
    assert len(t.requests) == 4
    prev_end = None
    for r in t.requests:
        q = parse_qs(r.query)
        frm, to = int(q["from"][0]), int(q["to"][0])
        assert to - frm < 30 * 86400
        if prev_end is not None:
            assert frm == prev_end + 1                      # contiguous, no gap
        prev_end = to
    assert prev_end == int(dt(2023, 4, 1).timestamp()) - 1


def test_trades_outside_range_are_dropped():
    c, _ = connector(route({"/spot/my_trades": "trades_page1.json"}))
    assert list(c.fetch(Kind.TRADE, dt(2024, 1, 1), dt(2024, 1, 2))) == []


def test_trades_page_cap_raises(monkeypatch):
    monkeypatch.setattr(gate_mod, "_TRADES_LIMIT", 3)
    monkeypatch.setattr(gate_mod, "_TRADES_MAX_OFFSET", 3)
    c, _ = connector(route({"/spot/my_trades": "trades_page1.json"}))
    with pytest.raises(SourceError, match="100,000"):
        list(c.fetch(Kind.TRADE, dt(2023, 11, 1), dt(2023, 11, 2)))


# ------------------------------------------------------------------ deposits / withdrawals
def test_deposit_normalisation_and_status_mapping():
    c, _ = connector(route({"/wallet/deposits": "deposits.json"}))
    evs = {e.external_id: e for e in c.fetch(Kind.DEPOSIT, dt(2023, 11, 1), dt(2023, 11, 3))}
    assert set(evs) == {"d123456", "210496", "210497"}
    done = evs["210496"]
    assert done.kind is Kind.DEPOSIT and done.status == "completed"
    assert done.base_asset == "USDT" and done.base_qty == Decimal("222.61")
    assert done.network == "TRX" and done.tx_hash == "128988928203223323290"
    assert done.address == "1HkxtBAMrA3tP5ENnYY2CZortjZvFDH5Cs"
    assert evs["d123456"].status == "failed" and evs["d123456"].raw["refund_status"] == "REFUNDING"
    assert evs["210497"].status == "pending"


def test_deposit_offset_pagination_and_windows():
    seen = []

    def handler(req):
        q = parse_qs(req.query)
        off = int(q["offset"][0])
        seen.append((int(q["from"][0]), off))
        n = 100 if off == 0 else 1
        base = int(dt(2023, 11, 1).timestamp())
        return 200, [{"id": f"x{off}-{i}", "timestamp": str(base + 60 * (off + i)), "currency": "USDT",
                      "amount": "1", "chain": "TRX", "status": "DONE", "txid": f"t{off}{i}", "address": "a"}
                     for i in range(n)]

    c, t = connector(route({"/wallet/deposits": handler}))
    evs = list(c.fetch(Kind.DEPOSIT, dt(2023, 11, 1), dt(2023, 11, 5)))
    assert len(evs) == 101
    assert [o for _, o in seen] == [0, 100]
    assert evs == sorted(evs, key=lambda e: (e.ts, e.external_id))


def test_withdrawals_accept_nested_docs_shape_and_flat_shape():
    c, _ = connector(route({"/wallet/withdrawals": "withdrawals_nested.json"}))
    [w] = list(c.fetch(Kind.WITHDRAWAL, dt(2023, 11, 1), dt(2023, 11, 3)))
    assert w.external_id == "w1879219868" and w.kind is Kind.WITHDRAWAL
    assert w.base_qty == Decimal("4.023") and w.fee_qty == Decimal("0") and w.fee_asset == "USDT"
    assert w.network == "BSC" and w.status == "completed"
    c2, _ = connector(route({"/wallet/withdrawals": "withdrawals_flat.json"}))
    flat = {e.external_id: e for e in c2.fetch(Kind.WITHDRAWAL, dt(2023, 11, 1), dt(2023, 11, 3))}
    assert flat["w1"].status == "completed" and flat["w1"].tx_hash == "0xaa"
    assert flat["w2"].status == "cancelled" and flat["w2"].tx_hash is None


def test_wallet_windows_are_at_most_30_days():
    c, t = connector(route({"/wallet/deposits": lambda r: (200, [])}))
    list(c.fetch(Kind.DEPOSIT, dt(2023, 1, 1), dt(2023, 3, 20)))
    for r in t.requests:
        q = parse_qs(r.query)
        assert int(q["to"][0]) - int(q["from"][0]) < 30 * 86400
    assert len(t.requests) == 3


# ------------------------------------------------------------------ P2P
P2P = "/p2p/merchant/transaction/get_completed_transaction_list"


def test_p2p_normalisation_ngn():
    c, _ = connector(route({P2P: "p2p_ngn.json"}), {**CREDS, "p2p_crypto": "USDT", "p2p_fiat": "NGN"})
    evs = {e.external_id: e for e in c.fetch(Kind.P2P_ORDER, dt(2023, 11, 1), dt(2023, 11, 3))}
    assert set(evs) == {"50000001", "50000002", "50000003"}
    b = evs["50000001"]
    assert b.kind is Kind.P2P_ORDER and b.side is Side.BUY and b.status == "completed"
    assert b.base_asset == "USDT" and b.base_qty == Decimal("8.00")
    assert b.quote_asset == "NGN" and b.quote_qty == Decimal("12004.00") and b.price == Decimal("1500.50")
    assert b.counterparty == "counterparty_demo" and b.payment_method == "bank"
    assert b.payment_reference == "50000001"
    assert evs["50000002"].side is Side.SELL and evs["50000002"].status == "cancelled"
    assert evs["50000003"].status == "pending"


def test_p2p_doc_example_record():
    c, _ = connector(route({P2P: "p2p_doc_example.json"}), {**CREDS, "p2p_crypto": "USDT", "p2p_fiat": "USD"})
    [e] = list(c.fetch(Kind.P2P_ORDER, dt(2025, 12, 1), dt(2025, 12, 31)))
    assert e.external_id == "40000001" and e.ts == datetime.fromtimestamp(1765787229, UTC)
    assert e.price == Decimal("1.100") and e.quote_asset == "USD"


def test_p2p_queries_each_crypto_fiat_pair_and_window():
    c, t = connector(route({P2P: "p2p_empty.json"}))
    list(c.fetch(Kind.P2P_ORDER, dt(2023, 1, 1), dt(2023, 7, 1)))        # 181 days = 3 windows of <=89
    bodies = [json.loads(r.body) for r in t.requests]
    assert len(bodies) == 4 * 3
    assert {b["crypto_currency"] for b in bodies} == {"USDT", "USDC", "BTC", "ETH"}
    assert {b["fiat_currency"] for b in bodies} == {"NGN"}
    assert all(b["end_time"] - b["start_time"] < 89 * 86400 for b in bodies)
    assert all(b["per_page"] == 200 and b["page"] == 1 for b in bodies)


def test_p2p_pagination():
    full = {"timestamp": 1.0, "code": 0, "message": "success", "version": "1.0.0",
            "data": {"list": [{"type_buy": 1, "timestamp": 1698840000 + i, "rate": "1", "amount": "1",
                               "total": "1", "txid": 7000 + i, "status": "finished",
                               "currency_type": "USDT", "want_type": "NGN"} for i in range(200)]}}
    calls = []

    def handler(req):
        body = json.loads(req.body)
        calls.append(body["page"])
        return (200, full) if body["page"] == 1 else (200, fx("p2p_ngn.json"))

    c, _ = connector(route({P2P: handler}), {**CREDS, "p2p_crypto": "USDT", "p2p_fiat": "NGN"})
    evs = list(c.fetch(Kind.P2P_ORDER, dt(2023, 11, 1), dt(2023, 11, 3)))
    assert calls == [1, 2] and len(evs) == 203


def test_p2p_error_code_surfaces_and_does_not_lose_other_kinds():
    table = {"/spot/my_trades": "trades_doc_example.json", "/wallet/deposits": "deposits.json",
             "/wallet/withdrawals": "withdrawals_flat.json", P2P: "p2p_error.json"}
    c, _ = connector(route(table))
    res = c.sync(dt(2023, 11, 1), dt(2023, 11, 3))
    assert "p2p_order" in res.errors and "refused" in res.errors["p2p_order"]
    kinds = {e.kind for e in res.events}
    assert {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL} <= kinds
    assert res.events == sorted(res.events, key=lambda e: e.ts)
    assert all(not isinstance(v, float) for e in res.events for v in (e.base_qty, e.price, e.fee_qty))


def test_stable_external_ids_across_syncs():
    table = {"/spot/my_trades": "trades_page1.json", "/wallet/deposits": "deposits.json",
             "/wallet/withdrawals": "withdrawals_flat.json", P2P: "p2p_empty.json"}
    keys = []
    for _ in range(2):
        c, _t = connector(route(table))
        keys.append([e.dedupe_key for e in c.sync(dt(2023, 11, 1), dt(2023, 11, 3)).events])
    assert keys[0] == keys[1] and len(set(keys[0])) == len(keys[0])
