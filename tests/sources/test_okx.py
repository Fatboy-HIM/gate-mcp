"""Offline tests for the OKX v5 connector. Fixtures follow the example responses in the official docs
(timestamps shifted into the window of the fixed test clock)."""
import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import okx as okx_mod
from ceeledger_sources.connectors.okx import CONNECTOR, OkxConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY, SECRET, PASS = "okx_TESTKEY", "22582BD0CFF14C41EDBF1AB98506286D", "my-passphrase"
CREDS = {"api_key": KEY, "api_secret": SECRET, "passphrase": PASS}
UTC = timezone.utc
SINCE, UNTIL = datetime(2023, 10, 1, tzinfo=UTC), datetime(2023, 11, 15, tzinfo=UTC)


def fx(name):
    return load_fixture("okx", name)


def connector(handler):
    http, transport = make_client(handler)
    return OkxConnector(CREDS, http=http, clock=lambda: FIXED_NOW), transport


def route(table):
    def handler(req):
        path = req.url.split("okx.com", 1)[1]
        entry = table[path]
        return entry(req) if callable(entry) else (200, fx(entry))
    return handler


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def test_registry_and_info():
    assert CONNECTOR is OkxConnector
    assert registry.get("okx") is OkxConnector
    i = OkxConnector.info
    assert i.slug == "okx" and i.status == "fixture_tested" and i.p2p == "none"
    assert {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.CONVERT, Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL} <= i.supports
    assert Kind.P2P_ORDER not in i.supports


# ---------------------------------------------------------------- signing
def test_signature_matches_independent_computation():
    seen = {}

    def handler(req):
        seen["req"] = req
        return 200, fx("account_config_readonly.json")

    c, _ = connector(handler)
    c.verify()
    req = seen["req"]
    ts = "2023-11-14T22:13:20.123Z"                     # FIXED_NOW rendered as OKX ISO-ms
    assert req.headers["OK-ACCESS-TIMESTAMP"] == ts
    pre = ts + "GET" + "/api/v5/account/config"
    expect = base64.b64encode(hmac.new(SECRET.encode(), pre.encode(), hashlib.sha256).digest()).decode()
    assert req.headers["OK-ACCESS-SIGN"] == expect
    assert req.headers["OK-ACCESS-KEY"] == KEY and req.headers["OK-ACCESS-PASSPHRASE"] == PASS


def test_signature_includes_query_string_in_request_path():
    seen = {}

    def handler(req):
        seen["req"] = req
        return 200, fx("empty.json")

    c, _ = connector(handler)
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    req = seen["req"]
    pre = "2023-11-14T22:13:20.123Z" + "GET" + "/api/v5/asset/deposit-history?" + req.query
    expect = base64.b64encode(hmac.new(SECRET.encode(), pre.encode(), hashlib.sha256).digest()).decode()
    assert req.headers["OK-ACCESS-SIGN"] == expect


def test_public_ping_is_unsigned():
    c, t = connector(route({"/api/v5/public/time": "time.json"}))
    r = c.ping()
    assert r["ok"] and r["server_time"] == "2023-11-14T22:13:20Z" and r["skew_ms"] == 0
    assert "OK-ACCESS-SIGN" not in t.requests[0].headers


def test_only_get_requests_and_no_body():
    table = {
        "/api/v5/account/config": "account_config_readonly.json",
        "/api/v5/trade/fills-history": "fills_margin.json",
        "/api/v5/asset/deposit-history": "empty.json",
        "/api/v5/asset/withdrawal-history": "empty.json",
        "/api/v5/asset/convert/history": "empty.json",
        "/api/v5/fiat/deposit-order-history": "empty.json",
        "/api/v5/fiat/withdrawal-order-history": "empty.json",
    }
    c, t = connector(route(table))
    c.verify()
    c.sync(SINCE, UNTIL)
    assert t.requests and all(r.method == "GET" and r.body is None for r in t.requests)
    paths = {r.url.split("okx.com")[1] for r in t.requests}
    assert paths <= set(table)
    assert not any(w in p for p in paths for w in ("order", "cancel", "transfer", "withdrawal/") if p.endswith(w))


def test_secrets_never_in_urls():
    c, t = connector(route({"/api/v5/asset/deposit-history": "empty.json"}))
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    for r in t.requests:
        assert SECRET not in r.full_url and PASS not in r.full_url


# ---------------------------------------------------------------- verify
def test_verify_flags_trade_and_withdraw():
    c, _ = connector(route({"/api/v5/account/config": "account_config_full.json"}))
    v = c.verify()
    assert v.ok and sorted(v.permissions_found) == ["read_only", "trade", "withdraw"]
    assert len(v.risky_permissions) == 2
    assert any(r.startswith("trade") for r in v.risky_permissions)
    assert any(r.startswith("withdraw") for r in v.risky_permissions)
    assert any("IP whitelist" in w for w in v.warnings)
    assert "UID 44705892343619584" in v.account_label


def test_verify_read_only_is_clean():
    c, _ = connector(route({"/api/v5/account/config": "account_config_readonly.json"}))
    v = c.verify()
    assert v.risky_permissions == [] and v.warnings == [] and v.permissions_found == ["read_only"]


# ---------------------------------------------------------------- trades
def test_fills_pagination_by_bill_id_and_normalisation(monkeypatch):
    monkeypatch.setattr(okx_mod, "PAGE_LIMIT", 2)
    calls = []

    def handler(req):
        p = q(req)
        calls.append(p)
        if p["instType"] == "MARGIN":
            return 200, fx("fills_margin.json")
        return 200, fx("fills_p2.json" if "after" in p else "fills_p1.json")

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    spot_calls = [p for p in calls if p["instType"] == "SPOT"]
    assert len(spot_calls) == 2
    assert "after" not in spot_calls[0] and spot_calls[1]["after"] == "680800019754098688"   # oldest billId on page 1
    assert spot_calls[0]["limit"] == "2"
    assert [e.external_id for e in evs] == [
        "680800019754098600", "680800019754098688", "680800019754098703", "680800019754098800"]
    buy = next(e for e in evs if e.external_id == "680800019754098688")
    assert buy.kind == Kind.TRADE and buy.side == Side.BUY
    assert (buy.base_asset, buy.quote_asset) == ("BTC", "USDT")
    assert buy.base_qty == Decimal("0.00192834") and buy.price == Decimal("51858")
    assert buy.quote_qty == Decimal("0.00192834") * Decimal("51858")
    assert buy.fee_asset == "BTC" and buy.fee_qty == Decimal("0.00000192834")   # negative OKX fee -> positive charge
    assert buy.ts == datetime(2023, 11, 3, 8, 26, 40, tzinfo=UTC)
    assert isinstance(buy.base_qty, Decimal) and buy.raw["tradeId"] == "744876980"
    sell = next(e for e in evs if e.external_id == "680800019754098703")
    assert sell.side == Side.SELL and sell.fee_asset == "USDT"
    margin = next(e for e in evs if e.external_id == "680800019754098800")
    assert margin.fee_qty == Decimal("-0.01")                                    # rebate stays negative


def test_fills_window_is_clamped_to_three_months_and_sends_begin_end():
    calls = []

    def handler(req):
        calls.append(q(req))
        return 200, fx("empty.json")

    c, _ = connector(handler)
    long_ago = datetime(2022, 1, 1, tzinfo=UTC)
    list(c.fetch(Kind.TRADE, long_ago, UNTIL))
    begin = int(calls[0]["begin"])
    assert begin > int(long_ago.timestamp() * 1000)
    age_days = (FIXED_NOW * 1000 - begin) / 86_400_000
    assert 89 <= age_days <= 90                      # clamped to the documented 3-month history
    assert calls[0]["end"] == str(int(UNTIL.timestamp() * 1000))
    assert {c_["instType"] for c_ in calls} == {"SPOT", "MARGIN"}


def test_fills_outside_window_filtered():
    c, _ = connector(route({"/api/v5/trade/fills-history": "fills_p1.json"}))
    evs = list(c.fetch(Kind.TRADE, datetime(2023, 11, 7, tzinfo=UTC), UNTIL))
    assert evs == []                                  # both fixture fills are before 7 Nov


# ---------------------------------------------------------------- deposits / withdrawals
def test_deposit_pagination_uses_after_only_and_normalises(monkeypatch):
    monkeypatch.setattr(okx_mod, "PAGE_LIMIT", 2)
    calls = []

    def handler(req):
        p = q(req)
        calls.append(p)
        return 200, fx("deposits_p2.json" if int(p["after"]) < int(UNTIL.timestamp() * 1000) else "deposits_p1.json")

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert len(calls) == 2
    assert calls[0]["after"] == str(int(UNTIL.timestamp() * 1000))
    assert calls[1]["after"] == "1699200000000"                    # oldest ts of page 1
    assert all("before" not in p for p in calls)                   # docs: error 50039 for 'before' on ts paging
    assert [e.external_id for e in evs] == ["88****30", "88****33", "88****34"]
    done = next(e for e in evs if e.external_id == "88****33")
    assert done.kind == Kind.DEPOSIT and done.status == "completed"
    assert done.base_asset == "USDT" and done.base_qty == Decimal("1")
    assert done.network == "TRC20" and done.tx_hash.startswith("fee235b3e812")
    assert done.address.startswith("TN4hGjVXMzy")
    pending = next(e for e in evs if e.external_id == "88****34")
    assert pending.status == "pending" and pending.base_qty == Decimal("250")
    eth = next(e for e in evs if e.base_asset == "ETH")
    assert eth.network == "Ethereum"


def test_deposit_stops_when_older_than_since(monkeypatch):
    monkeypatch.setattr(okx_mod, "PAGE_LIMIT", 2)
    calls = []

    def handler(req):
        calls.append(q(req))
        return 200, fx("deposits_p1.json")

    c, _ = connector(handler)
    evs = list(c.fetch(Kind.DEPOSIT, datetime(2023, 11, 6, tzinfo=UTC), UNTIL))
    assert len(calls) == 1                           # oldest row (5 Nov) is already before `since` -> stop paging
    assert [e.external_id for e in evs] == ["88****34"]


def test_withdrawal_statuses_fee_and_fields():
    c, _ = connector(route({"/api/v5/asset/withdrawal-history": "withdrawals.json"}))
    evs = {e.external_id: e for e in c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL)}
    ok = evs["15447421"]
    assert ok.kind == Kind.WITHDRAWAL and ok.status == "completed"
    assert ok.base_asset == "ETH" and ok.base_qty == Decimal("0.029809")
    assert ok.fee_asset == "ETH" and ok.fee_qty == Decimal("0.007")
    assert ok.network == "Ethereum" and ok.address.startswith("0xa30d1fab")
    assert evs["15447400"].status == "cancelled" and evs["15447400"].tx_hash is None
    assert evs["15447399"].status == "pending"


# ---------------------------------------------------------------- convert
def test_convert_history():
    c, _ = connector(route({"/api/v5/asset/convert/history": "convert.json"}))
    evs = {e.external_id: e for e in c.fetch(Kind.CONVERT, SINCE, UNTIL)}
    ok = evs["trader16461885203381437"]
    assert ok.kind == Kind.CONVERT and ok.side == Side.BUY and ok.status == "completed"
    assert (ok.base_asset, ok.quote_asset) == ("ETH", "USDT")
    assert ok.base_qty == Decimal("0.01023052") and ok.quote_qty == Decimal("30") and ok.price == Decimal("2932.401044")
    assert evs["trader16461885203381438"].status == "failed"


# ---------------------------------------------------------------- fiat
@pytest.mark.parametrize("kind,path,fixture", [
    (Kind.FIAT_DEPOSIT, "/api/v5/fiat/deposit-order-history", "fiat_deposits.json"),
    (Kind.FIAT_WITHDRAWAL, "/api/v5/fiat/withdrawal-order-history", "fiat_withdrawals.json"),
])
def test_fiat_orders_bisect_full_pages_and_normalise(monkeypatch, kind, path, fixture):
    monkeypatch.setattr(okx_mod, "PAGE_LIMIT", 2)
    calls = []

    def handler(req):
        p = q(req)
        calls.append(p)
        lo, hi = int(p["after"]), int(p["before"])
        rows = [r for r in fx(fixture)["data"] if lo <= int(r["cTime"]) <= hi][: int(p["limit"])]
        return 200, {"code": "0", "msg": "", "data": rows}

    c, _ = connector(route({path: handler}))
    evs = list(c.fetch(kind, SINCE, UNTIL))
    assert len(calls) > 1                                         # full page -> window was split
    assert len(evs) == 2 and len({e.external_id for e in evs}) == 2
    assert all(e.kind == kind and e.base_asset == "TRY" and e.payment_method == "TR_BANKS" for e in evs)
    by_status = {e.status for e in evs}
    assert by_status <= {"completed", "pending", "cancelled"}
    first = min(evs, key=lambda e: e.ts)
    assert first.base_qty in (Decimal("50000"), Decimal("2500"))
    assert first.payment_reference == first.external_id


# ---------------------------------------------------------------- errors
def test_error_code_mapping():
    c, _ = connector(route({"/api/v5/asset/deposit-history": lambda r: (200, fx("error_ratelimit.json"))}))
    with pytest.raises(RateLimitError):
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    c, _ = connector(route({"/api/v5/asset/deposit-history": lambda r: (200, fx("error_perm.json"))}))
    with pytest.raises(SourcePermissionError):
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    c, _ = connector(route({"/api/v5/asset/deposit-history": lambda r: (200, fx("error_ts.json"))}))
    with pytest.raises(AuthError, match="clock"):
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    c, _ = connector(route({"/api/v5/asset/deposit-history": lambda r: (200, {"code": "51000", "msg": "bad"})}))
    with pytest.raises(ApiError):
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))


def test_http_401_is_auth_error():
    c, _ = connector(lambda r: (401, {"code": "50113", "msg": "Invalid signature"}))
    with pytest.raises(AuthError):
        c.verify()


def test_missing_credentials_and_unsupported_kind():
    http, _ = make_client(lambda r: (200, {}))
    c = OkxConnector({"api_key": "x"}, http=http, clock=lambda: FIXED_NOW)
    with pytest.raises(SourceError):
        c.verify()
    c2, _ = connector(lambda r: (200, fx("empty.json")))
    with pytest.raises(SourceError):
        list(c2.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    res = c2.sync(SINCE, UNTIL, kinds=[Kind.P2P_ORDER])
    assert "p2p_order" in res.errors


def test_sync_collects_all_kinds_and_sorts():
    table = {
        "/api/v5/trade/fills-history": lambda r: (200, fx("fills_p1.json") if q(r)["instType"] == "SPOT" else fx("empty.json")),
        "/api/v5/asset/deposit-history": "deposits_p2.json",
        "/api/v5/asset/withdrawal-history": "withdrawals.json",
        "/api/v5/asset/convert/history": "convert.json",
        "/api/v5/fiat/deposit-order-history": "empty.json",
        "/api/v5/fiat/withdrawal-order-history": "empty.json",
    }
    c, _ = connector(route(table))
    res = c.sync(SINCE, UNTIL)
    assert res.errors == {}
    kinds = {e.kind for e in res.events}
    assert kinds == {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.CONVERT}
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)
    assert res.coverage["trade"]["first"] and "3 months" in res.coverage["trade"]["note"]
