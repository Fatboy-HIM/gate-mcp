"""Offline tests for the MEXC spot v3 connector. Fixtures follow the example responses in the official docs
(timestamps shifted into the window of the fixed test clock)."""
import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import mexc as mexc_mod
from ceeledger_sources.connectors.mexc import CONNECTOR, MexcConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY, SECRET = "mx0_TESTKEY", "TESTSECRET123"
CREDS = {"api_key": KEY, "api_secret": SECRET}
UTC = timezone.utc
SINCE, UNTIL = datetime(2023, 10, 20, tzinfo=UTC), datetime(2023, 11, 15, tzinfo=UTC)
NOW_MS = 1700000000123


def fx(name):
    return load_fixture("mexc", name)


def connector(handler, creds=CREDS):
    http, transport = make_client(handler)
    return MexcConnector(creds, http=http, clock=lambda: FIXED_NOW), transport


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def path(req):
    return req.url.split("mexc.com", 1)[1]


def windowed(rows, time_key):
    """Answer like the exchange: only rows with startTime <= t <= endTime, at most `limit` of them."""
    def fn(req):
        p = q(req)
        lo, hi = int(p["startTime"]), int(p["endTime"])
        out = [r for r in rows if lo <= int(r[time_key]) <= hi][: int(p["limit"])]
        return 200, out
    return fn


def standard_routes(**over):
    table = {
        "/api/v3/time": lambda r: (200, fx("time.json")),
        "/api/v3/account": lambda r: (200, fx("account_full.json")),
        "/api/v3/exchangeInfo": lambda r: (200, fx("exchange_info.json")),
        "/api/v3/capital/deposit/hisrec": windowed(fx("deposits.json"), "insertTime"),
        "/api/v3/capital/withdraw/history": windowed(fx("withdrawals.json"), "applyTime"),
        "/api/v3/myTrades": lambda r: (200, {"BTCUSDT": fx("trades_btcusdt.json"),
                                             "ETHUSDT": fx("trades_ethusdt.json")}.get(q(r)["symbol"], [])),
    }
    table.update(over)

    def handler(req):
        return table[path(req)](req)
    return handler


# ---------------------------------------------------------------- basics / signing
def test_registry_and_info():
    assert CONNECTOR is MexcConnector
    assert registry.get("mexc") is MexcConnector
    i = MexcConnector.info
    assert i.slug == "mexc" and i.status == "fixture_tested" and i.p2p == "partial"
    assert i.supports == frozenset({Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.P2P_ORDER})
    assert next(f for f in i.auth_fields if f.name == "api_secret").secret
    assert not next(f for f in i.auth_fields if f.name == "symbols").required


def test_docs_signature_example_reproduced_independently():
    """The documented POST /api/v3/order example: the same HMAC rule our GET signer uses."""
    secret = "45d0b3c26f2644f19bfb98b07741b2f5"
    total = "symbol=BTCUSDT&side=BUY&type=LIMIT&quantity=1&price=11&recvWindow=5000&timestamp=1644489390087"
    assert hmac.new(secret.encode(), total.encode(), hashlib.sha256).hexdigest() == \
        "fd3e4e8543c5188531eb7279d68ae7d26a573d0fc5ab0d18eb692451654d837a"
    from ceeledger_sources.core.signing import hmac_hex
    assert hmac_hex(secret, total) == "fd3e4e8543c5188531eb7279d68ae7d26a573d0fc5ab0d18eb692451654d837a"


def test_request_is_signed_over_the_exact_query_and_header_set():
    seen = {}

    def handler(req):
        seen["req"] = req
        return 200, fx("account_readonly.json")

    c, _ = connector(handler)
    c.verify()
    req = seen["req"]
    assert req.headers["X-MEXC-APIKEY"] == KEY
    assert req.body is None and req.method == "GET"
    unsigned, sig = req.query.rsplit("&signature=", 1)
    assert unsigned == f"recvWindow=5000&timestamp={NOW_MS}"
    assert sig == hmac.new(SECRET.encode(), unsigned.encode(), hashlib.sha256).hexdigest()
    assert sig == sig.lower() and len(sig) == 64


def test_signed_query_with_parameters_keeps_order_and_signature_last():
    seen = []

    def handler(req):
        seen.append(req)
        return 200, []

    c, _ = connector(handler)
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    req = seen[0]
    unsigned, sig = req.query.rsplit("&signature=", 1)
    assert sig == hmac.new(SECRET.encode(), unsigned.encode(), hashlib.sha256).hexdigest()
    assert q(req)["limit"] == "1000" and "signature" in q(req)


def test_public_calls_are_unsigned():
    c, t = connector(standard_routes())
    r = c.ping()
    assert r["ok"] and r["server_time"] == "2023-11-14T22:13:20Z" and r["skew_ms"] == 0
    assert "X-MEXC-APIKEY" not in t.requests[0].headers and "signature" not in t.requests[0].query


def test_only_get_and_no_secret_leak():
    p2p_rows = lambda r: (200, fx("p2p_p2.json"))
    c, t = connector(standard_routes(**{"/api/v3/fiat/market/order/paginationV2": p2p_rows}))
    c.verify()
    c.sync(SINCE, UNTIL)
    assert t.requests and all(r.method == "GET" and r.body is None for r in t.requests)
    for r in t.requests:
        assert SECRET not in r.full_url
        assert not any(bad in path(r) for bad in ("/order/test", "withdraw/apply", "transfer", "cancel", "deal"))
        assert path(r) in {"/api/v3/time", "/api/v3/account", "/api/v3/exchangeInfo", "/api/v3/myTrades",
                           "/api/v3/capital/deposit/hisrec", "/api/v3/capital/withdraw/history",
                           "/api/v3/fiat/market/order/paginationV2"}


# ---------------------------------------------------------------- verify
def test_verify_flags_trade_and_withdraw_capability():
    c, _ = connector(standard_routes())
    v = c.verify()
    assert v.ok and len(v.risky_permissions) == 2
    assert {"canTrade=true", "canWithdraw=true", "canDeposit=true", "type:SPOT"} <= set(v.permissions_found)
    assert any("does not say" in w for w in v.warnings)


def test_verify_read_only_account_flags_nothing():
    c, _ = connector(standard_routes(**{"/api/v3/account": lambda r: (200, fx("account_readonly.json"))}))
    v = c.verify()
    assert v.risky_permissions == [] and "canTrade=false" in v.permissions_found
    assert not any("does not say" in w for w in v.warnings)


# ---------------------------------------------------------------- trades
def test_trades_symbol_discovery_and_normalisation():
    calls = []
    base = standard_routes()

    def handler(req):
        calls.append(req)
        return base(req)

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    traded = [q(r)["symbol"] for r in calls if path(r) == "/api/v3/myTrades"]
    # BTC and ETH from balances, EOS and USDT from deposits; XRP/DOGE are never touched (DOGE balance is zero)
    assert sorted(traded) == ["BTCUSDT", "EOSUSDT", "ETHBTC", "ETHUSDT"]
    assert [e.external_id for e in evs] == [
        "fad2af9e942049b6adbda1a271f990c6", "ee2af9e942049b6adbda1a271f990c6e", "aa2af9e942049b6adbda1a271f990c6f"]
    buy = evs[0]
    assert buy.kind == Kind.TRADE and buy.side == Side.BUY
    assert (buy.base_asset, buy.quote_asset) == ("BTC", "USDT")
    assert buy.base_qty == Decimal("0.01") and buy.price == Decimal("35000.5") and buy.quote_qty == Decimal("350.005")
    assert buy.fee_asset == "BTC" and buy.fee_qty == Decimal("0.00001")
    assert buy.ts == datetime(2023, 11, 3, 8, 26, 40, tzinfo=UTC)
    assert isinstance(buy.base_qty, Decimal) and buy.raw["orderId"]
    sell = evs[2]
    assert sell.side == Side.SELL and sell.fee_asset == "USDT"


def test_explicit_symbols_credential_is_included():
    calls = []
    base = standard_routes(**{"/api/v3/account": lambda r: (200, {"balances": [], "accountType": "SPOT"})})

    def handler(req):
        calls.append(req)
        return base(req)

    c, _ = connector(handler, creds=dict(CREDS, symbols="btcusdt, ETHUSDT"))
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    traded = {q(r)["symbol"] for r in calls if path(r) == "/api/v3/myTrades"}
    assert {"BTCUSDT", "ETHUSDT"} <= traded and len(evs) == 3


def test_trades_window_clamped_to_one_month():
    calls = []
    base = standard_routes()

    def handler(req):
        calls.append(req)
        return base(req)

    c, _ = connector(handler)
    list(c.fetch(Kind.TRADE, datetime(2022, 1, 1, tzinfo=UTC), UNTIL))
    first = next(q(r) for r in calls if path(r) == "/api/v3/myTrades")
    age_days = (NOW_MS - int(first["startTime"])) / 86_400_000
    assert 29 <= age_days <= 30
    assert int(first["endTime"]) == int(UNTIL.timestamp() * 1000) - 1
    assert first["limit"] == "1000"


def test_full_trade_page_bisects_window(monkeypatch):
    monkeypatch.setattr(mexc_mod, "TRADE_LIMIT", 2)
    calls = []
    base = standard_routes(**{"/api/v3/myTrades": lambda r: windowed(
        fx("trades_btcusdt.json") if q(r)["symbol"] == "BTCUSDT" else [], "time")(r)})

    def handler(req):
        calls.append(req)
        return base(req)

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    btc_calls = [r for r in calls if path(r) == "/api/v3/myTrades" and q(r)["symbol"] == "BTCUSDT"]
    assert len(btc_calls) > 1 and len(evs) == 2


def test_trade_window_refused_falls_back_to_daily_windows():
    base = standard_routes()
    attempts = []

    def my_trades(req):
        p = q(req)
        span = int(p["endTime"]) - int(p["startTime"])
        attempts.append(span)
        if span > 86_400_000:
            return 200, {"code": 30000, "msg": "time window too large"}
        if p["symbol"] != "BTCUSDT":
            return 200, []
        return windowed(fx("trades_btcusdt.json"), "time")(req)

    c, _ = connector(lambda r: base(r) if path(r) != "/api/v3/myTrades" else my_trades(r))
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert len(evs) == 2 and max(attempts) > 86_400_000 and attempts.count(max(attempts)) >= 1


# ---------------------------------------------------------------- deposits / withdrawals
def test_deposit_windows_normalisation_and_90_day_clamp():
    calls = []
    base = standard_routes()

    def handler(req):
        calls.append(req)
        return base(req)

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.DEPOSIT, datetime(2022, 1, 1, tzinfo=UTC), UNTIL))
    wins = [q(r) for r in calls if path(r) == "/api/v3/capital/deposit/hisrec"]
    assert all(int(w["endTime"]) - int(w["startTime"]) <= 7 * 86_400_000 for w in wins)    # 7-day windows
    assert (NOW_MS - int(wins[0]["startTime"])) / 86_400_000 <= 90                          # 90-day cap
    assert len(evs) == 3
    done, pending, rejected = evs
    assert done.kind == Kind.DEPOSIT and done.status == "completed"
    assert done.base_asset == "EOS" and done.base_qty == Decimal("50000") and done.network == "EOS"
    assert done.tx_hash.startswith("01391d1c") and done.address.startswith("0x20b7cf77")
    assert pending.status == "pending" and pending.base_qty == Decimal("100.5") and pending.network == "TRC20"
    assert rejected.status == "failed"
    assert len({e.external_id for e in evs}) == 3 and all(e.external_id for e in evs)


def test_deposit_ids_are_stable_across_syncs():
    c1, _ = connector(standard_routes())
    c2, _ = connector(standard_routes())
    a = [e.external_id for e in c1.fetch(Kind.DEPOSIT, SINCE, UNTIL)]
    b = [e.external_id for e in c2.fetch(Kind.DEPOSIT, SINCE, UNTIL)]
    assert a == b


def test_withdrawals_status_fee_and_hash():
    c, _ = connector(standard_routes())
    evs = {e.external_id: e for e in c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL)}
    ok = evs["bb17a2d452684f00a523c015d512a341"]
    assert ok.kind == Kind.WITHDRAWAL and ok.status == "completed"
    assert ok.base_asset == "EOS" and ok.base_qty == Decimal("10")
    assert ok.fee_asset == "EOS" and ok.fee_qty == Decimal("0.1")
    assert ok.tx_hash.startswith("0x0ced593b") and ok.network == "EOS" and ok.address == "zzqqqqqqqqqq"
    assert evs["w2"].status == "cancelled" and evs["w3"].status == "failed"
    assert evs["w4"].status == "pending" and evs["w4"].tx_hash == "dd99" and evs["w4"].base_asset == "USDT"


def test_full_wallet_page_bisects(monkeypatch):
    monkeypatch.setattr(mexc_mod, "WALLET_LIMIT", 2)
    calls = []
    base = standard_routes()

    def handler(req):
        calls.append(req)
        return base(req)

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL))
    assert len(evs) == 4                              # nothing lost although every page is capped at 2
    assert len(calls) > 4


# ---------------------------------------------------------------- P2P (merchants)
def test_p2p_scroll_pagination_and_normalisation():
    calls = []

    def p2p(req):
        p = q(req)
        calls.append(p)
        if "lastId" not in p:
            return 200, fx("p2p_p1.json")
        if p["lastId"] == "a1370592216728096769":
            assert p["lastCreateTime"] == "1699200000000"
            return 200, fx("p2p_p2.json")
        return 200, {"code": 0, "msg": "success", "data": []}

    c, _ = connector(standard_routes(**{"/api/v3/fiat/market/order/paginationV2": p2p}))
    evs = list(c.fetch(Kind.P2P_ORDER, datetime(2023, 10, 25, tzinfo=UTC), UNTIL))
    assert [e.external_id for e in evs] == [
        "a1370592216728096768", "a1370592216728096769", "a1370592216728096770"]
    assert "lastId" not in calls[0] and "lastCreateTime" not in calls[0]
    done, cancelled, paid = evs
    assert done.kind == Kind.P2P_ORDER and done.status == "completed" and done.side == Side.SELL
    assert (done.base_asset, done.quote_asset) == ("USDT", "NGN")
    assert done.base_qty == Decimal("0.9345") and done.quote_qty == Decimal("1402.19") and done.price == Decimal("1500.5")
    assert done.counterparty == "CoinKing" and done.payment_reference == "a1370592216728096768"
    assert cancelled.status == "cancelled" and cancelled.counterparty == "Tunde" and cancelled.payment_method is None
    assert paid.status == "pending" and paid.payment_method == "2"


def test_p2p_rows_shape_tolerance():
    assert MexcConnector._p2p_rows({"data": {"list": [{"a": 1}]}}) == [{"a": 1}]
    assert MexcConnector._p2p_rows({"data": [{"a": 1}]}) == [{"a": 1}]
    assert MexcConnector._p2p_rows({"data": None}) == []


def test_p2p_non_merchant_error_surfaces_and_other_kinds_survive():
    def deny(req):
        return 200, {"code": 30004, "msg": "no permission"}

    c, _ = connector(standard_routes(**{"/api/v3/fiat/market/order/paginationV2": deny}))
    res = c.sync(SINCE, UNTIL)
    assert "p2p_order" in res.errors and "no permission" in res.errors["p2p_order"]
    assert {e.kind for e in res.events} == {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL}


# ---------------------------------------------------------------- errors
def test_error_mapping():
    c, _ = connector(lambda r: (400, fx("err_signature.json")))
    with pytest.raises(AuthError):
        c.verify()
    c, _ = connector(lambda r: (200, fx("err_generic.json")))
    with pytest.raises(ApiError):
        c.verify()
    c, _ = connector(lambda r: (401, {"code": 700001, "msg": "API-key format invalid."}))
    with pytest.raises(AuthError):
        c.verify()
    c, _ = connector(lambda r: (429, {"msg": "Too many requests"}))
    with pytest.raises(RateLimitError):
        c.verify()
    c, _ = connector(lambda r: (418, {"msg": "banned"}))
    with pytest.raises(RateLimitError):
        c.verify()


def test_missing_credentials_and_unsupported_kind():
    http, _ = make_client(lambda r: (200, {}))
    c = MexcConnector({"api_key": "x"}, http=http, clock=lambda: FIXED_NOW)
    with pytest.raises(SourceError):
        c.verify()
    c2, _ = connector(standard_routes())
    res = c2.sync(SINCE, UNTIL, kinds=[Kind.CONVERT])
    assert "convert" in res.errors


def test_sync_end_to_end_sorted_with_coverage():
    c, _ = connector(standard_routes(**{"/api/v3/fiat/market/order/paginationV2": lambda r: (200, {"code": 0, "data": []})}))
    res = c.sync(SINCE, UNTIL)
    assert res.errors == {}
    assert {e.kind for e in res.events} == {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL}
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)
    assert "last month" in res.coverage["trade"]["note"]
