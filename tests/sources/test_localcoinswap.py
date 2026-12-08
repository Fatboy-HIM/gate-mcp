"""LocalCoinSwap connector: offline tests against fixtures shaped from the documented
GET /api/v2/trades/list/ example (https://localcoinswap.com/developers)."""
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors.localcoinswap import CONNECTOR, LocalCoinSwapConnector, map_status
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, SourceError, UnsupportedError
from ceeledger_sources.core.models import Kind, Side

from .conftest import load_fixture, make_client

SINCE = datetime(2026, 3, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 3, 10, tzinfo=timezone.utc)
CREDS = {"api_key": "lcs_a1b2c3d4_TESTSECRET", "username": "Ada_Trader"}  # case differs on purpose


def pages_handler(req):
    if req.url.endswith("/api/v2/trades/list/"):
        off = int(parse_qs(req.query).get("offset", ["0"])[0])
        name = {0: "trades_page1.json", 2: "trades_page2.json", 4: "trades_page3.json"}[off]
        return 200, load_fixture("localcoinswap", name)
    if req.url.endswith("/api/v2/currencies/active-cryptos/"):
        return 200, load_fixture("localcoinswap", "active_cryptos.json")
    return 404, {}


def make(creds=CREDS, handler=pages_handler):
    http, t = make_client(handler)
    return LocalCoinSwapConnector(creds, http=http), t


def test_export_registry_and_info():
    assert CONNECTOR is LocalCoinSwapConnector
    assert registry.get("localcoinswap") is LocalCoinSwapConnector
    i = CONNECTOR.info
    assert i.slug == "localcoinswap" and i.status == "fixture_tested" and i.p2p == "native"
    assert i.supports == frozenset({Kind.P2P_ORDER}) and i.category == "p2p"
    secret = {f.name for f in i.auth_fields if f.secret}
    assert secret == {"api_key"}


def test_auth_header_and_only_get_requests():
    c, t = make()
    c.sync(SINCE, UNTIL)
    assert t.requests and all(r.method == "GET" for r in t.requests)
    for r in t.requests:
        assert r.headers["Authorization"] == "ApiKey lcs_a1b2c3d4_TESTSECRET"
        assert "TESTSECRET" not in r.full_url          # secret only ever in the header, never the URL
        assert r.body is None
    # nothing outside the read-only trade list is called
    assert {r.url for r in t.requests} == {"https://api.localcoinswap.com/api/v2/trades/list/"}


def test_pagination_follows_offset_until_next_is_null():
    c, t = make()
    evs = list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    offsets = [parse_qs(r.query)["offset"][0] for r in t.requests]
    assert offsets == ["0", "2", "4"]
    assert all(parse_qs(r.query)["stage"] == ["past"] for r in t.requests)
    assert len(evs) == 3


def test_stops_early_when_older_than_window_start():
    c, t = make()
    since = datetime.fromtimestamp(1772442845 + 86400 * 2, tz=timezone.utc)  # page 2 holds older rows
    evs = list(c.fetch(Kind.P2P_ORDER, since, UNTIL))
    assert len(t.requests) == 2
    assert [e.external_id for e in evs] == ["f3c6120b-d63a-4a1f-9d18-f181c4be29c2"]


def test_normalisation_buy_and_sell_and_p2p_fields():
    c, _ = make()
    evs = {e.external_id: e for e in c.fetch(Kind.P2P_ORDER, SINCE, UNTIL)}
    buy = evs["f3c6120b-d63a-4a1f-9d18-f181c4be29c2"]
    assert buy.kind is Kind.P2P_ORDER and buy.source == "localcoinswap"
    assert buy.side is Side.BUY                      # I (ada_trader) am the buyer
    assert (buy.base_asset, buy.quote_asset) == ("USDT", "NGN")
    assert buy.base_qty == Decimal("100") and buy.quote_qty == Decimal("150000")
    assert buy.price == Decimal("1500")              # derived fiat/coin
    assert buy.counterparty == "hal_f"               # the seller
    assert buy.payment_method == "Bank Transfer"
    assert buy.payment_reference == buy.external_id
    assert buy.network == "TRC20" and buy.status == "completed"
    assert buy.ts == datetime(2026, 3, 5, 9, 14, 5, tzinfo=timezone.utc)
    assert buy.raw["uuid"] == buy.external_id

    sell = evs["0a1b2c3d-2222-4a63-9d18-f181c4be29c2"]
    assert sell.side is Side.SELL                    # I am the seller here
    assert sell.counterparty == "hal_f" and sell.payment_method == "Gift Card"
    assert sell.base_asset == "BTC" and sell.base_qty == Decimal("0.003")
    for e in evs.values():
        assert isinstance(e.base_qty, Decimal) and isinstance(e.quote_qty, Decimal) and isinstance(e.price, Decimal)
        assert e.ts.tzinfo is not None


def test_cancelled_and_dispute_lost_are_excluded_by_default():
    c, _ = make()
    evs = list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    assert {e.status for e in evs} == {"completed"}
    assert len(evs) == 3


def test_include_cancelled_marks_them_cancelled():
    c, _ = make({**CREDS, "include_cancelled": "1"})
    evs = list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    assert len(evs) == 5
    assert sorted(e.status for e in evs) == ["cancelled", "cancelled", "completed", "completed", "completed"]


def test_status_mapping():
    assert map_status("COMPLETED") == "completed"
    assert map_status("DISPUTE_RESOLVE_BUYER") == "completed"
    assert map_status("DISPUTE_RESOLVE_SELLER") == "cancelled"
    assert map_status("EXPIRED") == "cancelled"
    assert map_status("CRYPTO_REL_FAILED") == "failed"
    assert map_status("FUND_PAID") == "pending"
    assert map_status(None) == "pending"


def test_wrong_username_is_an_error_not_a_guess():
    c, _ = make({**CREDS, "username": "somebody_else"})
    res = c.sync(SINCE, UNTIL)
    assert res.events == [] and "neither the buyer nor the seller" in res.errors["p2p_order"]


def test_sync_dedupes_and_sorts_oldest_first():
    c, _ = make()
    res = c.sync(SINCE, UNTIL)
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)
    assert res.coverage["p2p_order"]["first"] and res.errors == {}


def test_missing_credentials_and_unsupported_kind():
    http, t = make_client(pages_handler)
    with pytest.raises(SourceError):
        LocalCoinSwapConnector({}, http=http).sync(SINCE, UNTIL)
    assert t.requests == []
    c, _ = make()
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))


def test_verify_is_one_read_and_warns_about_scopes():
    c, t = make()
    v = c.verify()
    assert v.ok and v.account_label == "Ada_Trader" and v.risky_permissions == []
    assert len(t.requests) == 1 and t.requests[0].method == "GET"
    assert any("READ scope only" in w for w in v.warnings)


def test_ping_is_unauthenticated_get():
    c, t = make()
    assert c.ping()["ok"]
    (req,) = t.requests
    assert req.method == "GET" and "Authorization" not in req.headers


def test_errors_401_and_scope_error_body():
    c, _ = make(handler=lambda r: (401, {"message": "no", "code": "not_authenticated", "error": True}))
    with pytest.raises(AuthError):
        c.verify()
    c, _ = make(handler=lambda r: (200, load_fixture("localcoinswap", "error_scope.json")))
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    assert ei.value.code == "api_key_scope"
