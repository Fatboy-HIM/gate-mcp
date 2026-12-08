"""Offline tests for the Busha connector. transfers/transactions fixtures are shaped from the Transfer and
Transaction schemas in the docs.busha.io OpenAPI (values illustrative); fills mirror the docs example."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import pytest

from ceeledger_sources.connectors.busha import CONNECTOR, BushaConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import AuthError, UnsupportedError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

KEY = "VURtNXhWcHVL_fake_busha_secret_key_base64=="
SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 3, 1, tzinfo=timezone.utc)


def route(req):
    p = urlparse(req.url).path
    q = parse_qs(req.query)
    cur = q.get("cursor", [""])[0]
    if p == "/health":
        return 200, load_fixture("busha", "health.json")
    if p == "/v1/balances":
        return 200, load_fixture("busha", "balances.json")
    for ep, name, nxt in (("/v1/transfers", "transfers", "CURSOR_PAGE_2"),
                          ("/v1/transactions", "transactions", "TX_CURSOR_2"),
                          ("/v1/exchange/fills", "fills", "FILL_CURSOR_2")):
        if p == ep:
            return 200, load_fixture("busha", f"{name}_p{'2' if cur == nxt else '1'}.json")
    return 404, {"error": {"name": "not_found", "message": "nope"}}


def make(handler=route, **creds):
    http, t = make_client(handler)
    c = BushaConnector({"api_key": KEY, **creds}, http=http, clock=lambda: FIXED_NOW)
    return c, t


def test_registry_and_info():
    assert CONNECTOR is BushaConnector and registry.get("busha") is BushaConnector
    assert BushaConnector.info.status == "fixture_tested"


def test_bearer_auth_and_profile_header():
    c, t = make(profile_id="CUS_abc123")
    list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    assert t.requests
    for r in t.requests:
        assert r.headers["Authorization"] == f"Bearer {KEY}"
        assert r.headers["X-BU-PROFILE-ID"] == "CUS_abc123"
    c2, t2 = make()
    list(c2.fetch(Kind.CONVERT, SINCE, UNTIL))
    assert "X-BU-PROFILE-ID" not in t2.requests[0].headers


def test_only_get_requests():
    c, t = make()
    c.verify()
    c.ping()
    for k in c.info.supports:
        list(c.fetch(k, SINCE, UNTIL))
    assert {r.method for r in t.requests} == {"GET"}
    assert all(r.body is None for r in t.requests)
    assert not any(x in r.url for r in t.requests for x in ("/quotes", "/orders", "/recipients"))


def test_sandbox_base_url():
    c, t = make(environment="sandbox")
    c.verify()
    assert t.requests[0].url.startswith("https://api.sandbox.busha.so/")


def test_cursor_pagination_and_date_params():
    c, t = make()
    evs = list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    calls = [r for r in t.requests if r.url.endswith("/v1/transfers")]
    assert len(calls) == 2
    q1, q2 = parse_qs(calls[0].query), parse_qs(calls[1].query)
    assert "cursor" not in q1 and q2["cursor"] == ["CURSOR_PAGE_2"]
    assert q1["start_date"] == ["2026-01-01"] and q1["end_date"] == ["2026-02-28"] and q1["sort"] == ["asc"]
    assert [e.external_id for e in evs] == ["TRF_sell0001", "TRF_buy00002", "TRF_fail0003"]  # deposit-only skipped


def test_sell_transfer_normalisation():
    c, _ = make()
    ev = [e for e in c.fetch(Kind.CONVERT, SINCE, UNTIL) if e.external_id == "TRF_sell0001"][0]
    assert ev.kind == Kind.CONVERT and ev.side == Side.SELL
    assert (ev.base_asset, ev.base_qty) == ("USDT", Decimal("100.5"))
    assert (ev.quote_asset, ev.quote_qty) == ("NGN", Decimal("145725"))
    assert ev.price == Decimal("145725") / Decimal("100.5")
    assert (ev.fee_asset, ev.fee_qty) == ("NGN", Decimal("500"))
    assert ev.status == "completed"
    assert ev.payment_reference == "Busha payout JAN"            # narration beats session id and quote ref
    assert ev.counterparty == "ADA OBI" and ev.payment_method == "Bank Transfer (GTBank)"
    assert ev.network == "TRC20" and ev.tx_hash.startswith("31b99c")
    assert ev.ts == datetime(2026, 1, 5, 10, 15, 30, tzinfo=timezone.utc)
    json.dumps(ev.to_dict(include_raw=True))


def test_buy_transfer_and_offset_timestamp():
    c, _ = make()
    ev = [e for e in c.fetch(Kind.CONVERT, SINCE, UNTIL) if e.external_id == "TRF_buy00002"][0]
    assert ev.side == Side.BUY and ev.base_asset == "USDT" and ev.base_qty == Decimal("199.5")
    assert ev.quote_asset == "NGN" and ev.quote_qty == Decimal("290000")
    assert ev.fee_asset == "USDT" and ev.fee_qty == Decimal("0.5")
    assert ev.ts == datetime(2026, 1, 20, 7, 0, tzinfo=timezone.utc)      # 08:00+01:00 -> UTC
    assert ev.payment_reference == "090267260120070000987654321098"        # session id of the pay_in bank leg


def test_refunded_transfer_is_failed():
    c, _ = make()
    ev = [e for e in c.fetch(Kind.CONVERT, SINCE, UNTIL) if e.external_id == "TRF_fail0003"][0]
    assert ev.status == "failed"


def test_fiat_and_crypto_deposits():
    c, _ = make()
    fiat = list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    assert [e.external_id for e in fiat] == ["txn_dep001"]
    d = fiat[0]
    assert d.base_asset == "NGN" and d.base_qty == Decimal("200000") and d.fee_qty == Decimal("100")
    assert d.counterparty == "ADA OBI" and d.payment_method == "Bank Transfer (Kuda)"
    assert d.payment_reference == "090267260103080000111111111111"
    assert d.ts == datetime(2026, 1, 3, 8, 0, 0, 123456, tzinfo=timezone.utc)
    crypto = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert [e.external_id for e in crypto] == ["txn_cdep02"]
    assert crypto[0].tx_hash == "abcd1234hash" and crypto[0].network == "Tron"


def test_withdrawals_sends_rewards_and_skipped_types():
    c, t = make()
    fw = list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))
    assert [e.external_id for e in fw] == ["txn_wd0001"]
    assert fw[0].payment_reference == "090267260105101500123456789012" and fw[0].base_qty == Decimal("145225")
    w = list(c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL))
    assert [e.external_id for e in w] == ["txn_snd003"]       # processing one is after the window
    assert w[0].counterparty == "Chioma Eze"
    w_all = list(c.fetch(Kind.WITHDRAWAL, SINCE, datetime(2026, 4, 1, tzinfo=timezone.utc)))
    assert [e.external_id for e in w_all] == ["txn_snd003", "txn_wdp006"] and w_all[-1].status == "pending"
    rw = list(c.fetch(Kind.REWARD, SINCE, UNTIL))
    assert [e.external_id for e in rw] == ["txn_rwd004"]
    # buys/sells/converts ledger rows are never imported (transfers cover them)
    allids = {e.external_id for k in (Kind.DEPOSIT, Kind.FIAT_DEPOSIT, Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL,
                                      Kind.REWARD, Kind.TRANSFER) for e in c.fetch(k, SINCE, UNTIL)}
    assert "txn_buy005" not in allids
    tx_calls = [r for r in t.requests if r.url.endswith("/v1/transactions")]
    assert all("type" in parse_qs(r.query) for r in tx_calls)


def test_fills_are_trades():
    c, t = make()
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert [e.external_id for e in evs] == ["9930447", "9930448"]
    a = evs[0]
    assert a.kind == Kind.TRADE and a.side == Side.SELL and a.base_asset == "USDT" and a.quote_asset == "NGN"
    assert a.price == Decimal("1372.30") and a.quote_qty == Decimal("2058450.00") and a.fee_qty == Decimal("0.00")
    assert evs[1].side == Side.BUY and evs[1].fee_qty == Decimal("2000")
    q = parse_qs([r for r in t.requests if "fills" in r.url][0].query)
    assert q["from"] == ["2026-01-01T00:00:00Z"] and q["limit"] == ["200"]


def test_verify_ok_and_bad_key():
    c, t = make()
    res = c.verify()
    assert res.ok and res.account_label == "BUS_jlKUYwF9z1ynQZ98bWbaP"
    assert any("full permissions" in w for w in res.warnings)
    assert KEY not in json.dumps(res.__dict__)
    assert [urlparse(r.url).path for r in t.requests] == ["/v1/balances"]
    bad, _ = make(lambda r: (401, {"error": {"name": "unauthorized", "message": "Unauthorized request"}}))
    assert not bad.verify().ok


def test_ping_is_unauthenticated():
    c, t = make()
    assert c.ping()["ok"]
    assert "Authorization" not in t.requests[0].headers and t.requests[0].url.endswith("/health")


def test_scope_error_is_per_kind_in_sync():
    def h(req):
        if urlparse(req.url).path == "/v1/exchange/fills":
            return 401, {"error": {"name": "unauthorized", "message": "missing scope"}}
        return route(req)
    c, _ = make(h)
    res = c.sync(SINCE, UNTIL)
    assert set(res.errors) == {"trade"}
    assert any(e.kind == Kind.CONVERT for e in res.events)


def test_api_error_body_shape():
    from ceeledger_sources.core.errors import ApiError
    c, _ = make(lambda r: (400, {"error": {"name": "bad_request", "message": "Invalid input data"}}))
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    assert ei.value.code == "bad_request"


def test_unsupported_kind():
    c, _ = make()
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
