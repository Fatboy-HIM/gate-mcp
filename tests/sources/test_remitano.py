"""Remitano connector: offline tests. Fixtures are shaped from the Swagger entity
V1_Entities_Trade (ref, price, coin_currency, coin_amount, status, fiat_amount, created_at, currency);
the status strings in them are placeholders because the docs do not enumerate them."""
import base64
import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors.remitano import (
    CONNECTOR, RemitanoConnector, canonical_string, content_md5, http_date, map_status,
)
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import AuthError, SourceError, UnsupportedError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

SINCE = datetime(2026, 3, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 3, 10, tzinfo=timezone.utc)
CREDS = {"api_key": "KEY123", "api_secret": "SECRET456"}


def handler(req):
    if not req.url.endswith("/trades"):
        return 200, {}
    q = parse_qs(req.query)
    if not q["from_date"][0].startswith("2026-03-01"):   # only the first 7-day window has data
        return 200, []
    return 200, load_fixture("remitano", "trades_buy.json" if q["trade_type"] == ["buy"] else "trades_sell.json")


def make(creds=CREDS, h=handler):
    http, t = make_client(h)
    return RemitanoConnector(creds, http=http, clock=lambda: FIXED_NOW), t


def test_export_registry_and_info():
    assert CONNECTOR is RemitanoConnector and registry.get("remitano") is RemitanoConnector
    i = CONNECTOR.info
    assert i.slug == "remitano" and i.status == "fixture_tested" and i.p2p == "partial"
    assert i.supports == frozenset({Kind.P2P_ORDER}) and i.category == "p2p"
    assert {f.name for f in i.auth_fields if f.secret} == {"api_secret"}


def test_md5_and_date_helpers():
    assert content_md5("") == "1B2M2Y8AsgTpgAmY7PhCfg=="      # base64(md5(b""))
    assert http_date(FIXED_NOW) == "Tue, 14 Nov 2023 22:13:20 GMT"


def test_apiauth_signature_matches_documented_scheme():
    c, t = make()
    c.verify()
    (req,) = t.requests
    date = "Tue, 14 Nov 2023 22:13:20 GMT"
    target = "/api/v2/trades?" + req.query
    canonical = f"GET,application/json,1B2M2Y8AsgTpgAmY7PhCfg==,{target},{date}"
    assert canonical == canonical_string("GET", "application/json", "1B2M2Y8AsgTpgAmY7PhCfg==", target, date)
    sig = base64.b64encode(hmac.new(b"SECRET456", canonical.encode(), hashlib.sha1).digest()).decode()
    assert req.headers["Authorization"] == f"APIAuth KEY123:{sig}"
    assert req.headers["Date"] == date and req.headers["Content-MD5"] == "1B2M2Y8AsgTpgAmY7PhCfg=="
    assert req.headers["Content-Type"] == "application/json"
    assert "SECRET456" not in req.full_url and "SECRET456" not in str(req.headers)


def test_only_get_requests_and_no_write_paths():
    c, t = make()
    c.ping()
    c.verify()
    c.sync(SINCE, UNTIL)
    assert t.requests and all(r.method == "GET" and r.body is None for r in t.requests)
    for r in t.requests:
        for forbidden in ("release", "cancel", "dispute", "mark_as_paid", "withdraw", "my_offers"):
            assert forbidden not in r.url


def test_date_windows_and_filters():
    c, t = make()
    list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    # 9 days -> two 7-day windows, each asked for buy and sell
    assert len(t.requests) == 4
    qs = [parse_qs(r.query) for r in t.requests]
    assert all(q["trade_status"] == ["completed"] for q in qs)
    assert [q["trade_type"][0] for q in qs] == ["buy", "sell", "buy", "sell"]
    assert qs[0]["from_date"] == ["2026-03-01T00:00:00Z"] and qs[0]["to_date"] == ["2026-03-08T00:00:00Z"]
    assert qs[2]["from_date"] == ["2026-03-08T00:00:00Z"] and qs[2]["to_date"] == ["2026-03-10T00:00:00Z"]


def test_normalisation_buy_vs_sell_and_exclusions():
    c, _ = make()
    evs = {e.external_id: e for e in c.fetch(Kind.P2P_ORDER, SINCE, UNTIL)}
    assert set(evs) == {"REM-1001", "REM-2001"}      # cancelled REM-1002 and disputed REM-2002 are not completed
    buy, sell = evs["REM-1001"], evs["REM-2001"]
    assert buy.kind is Kind.P2P_ORDER and buy.side is Side.BUY and sell.side is Side.SELL
    assert (buy.base_asset, buy.quote_asset) == ("USDT", "NGN")
    assert buy.base_qty == Decimal("100.25") and buy.quote_qty == Decimal("156440.125")
    assert buy.price == Decimal("1560.5")
    assert buy.payment_reference == "REM-1001"
    assert buy.counterparty is None and buy.payment_method is None   # not provided by Remitano
    assert buy.status == "completed"
    assert buy.ts == datetime(2026, 3, 3, 10, 0, tzinfo=timezone.utc)
    assert buy.raw["ref"] == "REM-1001"
    for e in evs.values():
        assert isinstance(e.base_qty, Decimal) and isinstance(e.price, Decimal)   # no float anywhere


def test_trade_returned_under_both_types_gets_no_guessed_side():
    def both(req):
        if parse_qs(req.query)["from_date"][0].startswith("2026-03-01"):
            return 200, load_fixture("remitano", "trades_buy.json")
        return 200, []
    c, _ = make(h=both)
    (ev,) = [e for e in c.fetch(Kind.P2P_ORDER, SINCE, UNTIL) if e.external_id == "REM-1001"]
    assert ev.side is None


def test_status_mapping_never_auto_completes_unknown():
    assert map_status("released") == "completed" and map_status("Completed") == "completed"
    assert map_status("cancelled") == "cancelled" and map_status("expired") == "cancelled"
    assert map_status("disputed") == "pending" and map_status("brand_new_state") == "pending"
    assert map_status(None) == "pending"


def test_window_bounds_filter_locally():
    c, _ = make()
    evs = list(c.fetch(Kind.P2P_ORDER, datetime(2026, 3, 4, tzinfo=timezone.utc), UNTIL))
    assert [e.external_id for e in evs] == ["REM-2001"]


def test_verify_credentials_and_unsupported():
    c, t = make()
    v = c.verify()
    assert v.ok and v.risky_permissions == [] and len(t.requests) == 1
    http, t2 = make_client(handler)
    with pytest.raises(SourceError):
        RemitanoConnector({"api_key": "x"}, http=http).sync(SINCE, UNTIL)
    assert t2.requests == []
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))


def test_verify_unexpected_shape_and_auth_error():
    c, _ = make(h=lambda r: (200, {"unexpected": True}))
    assert not c.verify().ok
    c, _ = make(h=lambda r: (401, {"error": "bad signature"}))
    with pytest.raises(AuthError):
        c.verify()


def test_ping_is_unauthenticated():
    c, t = make()
    assert c.ping()["ok"]
    (req,) = t.requests
    assert req.method == "GET" and req.url == "https://api.remitano.com/api/v2/doc"
    assert "Authorization" not in req.headers
