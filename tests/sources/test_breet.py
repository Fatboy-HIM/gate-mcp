"""Offline tests for the Breet connector. Fixtures are shaped from docs.breet.io OpenAPI examples; the
flagged deposit, the "completed" bank payout and the 2026-02 deposit are hand-built variations (inferred)."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import pytest

from ceeledger_sources.connectors.breet import CONNECTOR, BreetConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import AuthError, UnsupportedError
from ceeledger_sources.core.models import Kind

from .conftest import FIXED_NOW, load_fixture, make_client

APP_ID, SECRET = "b7362d4d-5254-45ae-9bba-23888d9ea046", "sk_breet_secret_value_123"
SINCE = datetime(2025, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 12, 1, tzinfo=timezone.utc)


def route(req):
    p = urlparse(req.url).path.replace("/v1", "", 1)
    page = parse_qs(req.query).get("page", ["1"])[0]
    if p == "/trades/transactions":
        return 200, load_fixture("breet", f"transactions_p{page}.json")
    if p == "/payments/withdrawals":
        return 200, load_fixture("breet", f"withdrawals_p{page}.json")
    if p == "/trades/assets":
        return 200, load_fixture("breet", "assets.json")
    if p == "/users/fetch-integration":
        return 200, load_fixture("breet", "integration.json")
    return 404, {"success": False, "message": "not found"}


def make(handler=route, **creds):
    http, t = make_client(handler)
    c = BreetConnector({"app_id": APP_ID, "app_secret": SECRET, **creds}, http=http, clock=lambda: FIXED_NOW)
    return c, t


def test_registry_and_info():
    assert CONNECTOR is BreetConnector
    assert registry.get("breet") is BreetConnector
    assert BreetConnector.info.status == "fixture_tested"
    assert BreetConnector.info.slug == "breet"


def test_auth_headers_and_env():
    c, t = make()
    list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    for r in t.requests:
        assert r.headers["x-app-id"] == APP_ID
        assert r.headers["x-app-secret"] == SECRET
        assert r.headers["X-Breet-Env"] == "production"
        assert "Authorization" not in r.headers
    c2, t2 = make(environment="sandbox")
    c2.verify()
    assert t2.requests[0].headers["X-Breet-Env"] == "sandbox"


def test_only_get_requests():
    c, t = make()
    c.verify()
    for k in (Kind.CONVERT, Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL):
        list(c.fetch(k, SINCE, UNTIL))
    assert t.requests and {r.method for r in t.requests} == {"GET"}
    assert all(r.body is None for r in t.requests)


def test_pagination_follows_meta():
    c, t = make()
    evs = list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    pages = [parse_qs(r.query)["page"][0] for r in t.requests if r.url.endswith("/trades/transactions")]
    assert pages == ["1", "2"]
    assert [e.external_id for e in evs] == ["692f91aa729255932afe9078", "692f91aa729255932afe9099",
                                            "693a04bd729255932afe9104"]


def test_convert_normalisation():
    c, _ = make()
    ev = list(c.fetch(Kind.CONVERT, SINCE, UNTIL))[0]
    assert ev.source == "breet" and ev.kind == Kind.CONVERT
    assert ev.ts == datetime(2025, 12, 3, 1, 26, 2, 354000, tzinfo=timezone.utc)
    assert ev.base_asset == "SOL" and ev.base_qty == Decimal("0.00025406")
    assert ev.quote_asset == "NGN" and ev.quote_qty == Decimal("20310.45645038847")
    assert isinstance(ev.quote_qty, Decimal) and ev.fee_qty == Decimal("1068.9713921257087")
    assert ev.tx_hash.startswith("aa801188") and ev.network == "Solana"
    assert ev.status == "completed"
    assert ev.raw["id"] == "692f91aa729255932afe9078"
    json.dumps(ev.to_dict(include_raw=True))     # raw must be serialisable (no Decimals)


def test_flagged_deposit_is_pending():
    c, _ = make()
    ev = [e for e in c.fetch(Kind.CONVERT, SINCE, UNTIL) if e.external_id.endswith("9099")][0]
    assert ev.status == "pending"


def test_time_window_filter_is_local():
    c, _ = make()
    evs = list(c.fetch(Kind.CONVERT, datetime(2026, 1, 1, tzinfo=timezone.utc), UNTIL))
    assert [e.external_id for e in evs] == ["693a04bd729255932afe9104"]


def test_fiat_withdrawal_reference_and_amounts():
    c, _ = make()
    evs = {e.external_id: e for e in c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL)}
    assert len(evs) == 3
    user_bearer = evs["696e55920cb40dd4e32cb7de"]          # amount == originalAmount, payoutAmount given
    assert user_bearer.base_asset == "NGN" and user_bearer.base_qty == Decimal("178645")
    assert user_bearer.fee_qty == Decimal("50")
    assert user_bearer.payment_reference == "Breet payout account"
    assert user_bearer.counterparty == "CHIROMA AHMED OLABANJI"
    assert user_bearer.payment_method == "Bank Transfer (OPay - Paycom)"
    assert user_bearer.status == "pending"
    biz = evs["696ac80f69bd4f47872d9dff"]                   # amount > originalAmount: business bore the fee
    assert biz.base_qty == Decimal("89347")
    done = evs["696e55920cb40dd4e32cb800"]
    assert done.status == "completed" and done.payment_reference == "Breet payout BR-20012026"
    assert done.base_qty == Decimal("178645")


def test_crypto_withdrawals():
    c, _ = make()
    evs = {e.external_id: e for e in c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL)}
    assert set(evs) == {"6972542dda40dd734b858946", "697251ed397a53d0cb7b228b"}
    stable = evs["6972542dda40dd734b858946"]
    assert stable.base_asset == "USDT" and stable.network == "SOL" and stable.address.startswith("14grJ")
    assert stable.payment_reference == "your-unique-ref"
    utxo = evs["697251ed397a53d0cb7b228b"]
    assert utxo.base_asset == "BTC" and utxo.base_qty == Decimal("0.00073912")
    assert utxo.fee_asset == "BTC" and utxo.fee_qty == Decimal("0.00002765")
    assert utxo.tx_hash == "4b0e...c31a" and utxo.status == "completed"


def test_verify_never_leaks_webhook_secret():
    c, t = make()
    res = c.verify()
    assert res.ok and res.account_label == "B-LBNS1M85"
    assert res.risky_permissions
    assert "FAKE_FIXTURE" not in json.dumps(res.__dict__)
    assert [r.url.split("/v1")[1] for r in t.requests] == ["/users/fetch-integration"]


def test_verify_bad_key():
    c, _ = make(lambda r: (401, {"success": False, "message": "unauthorized"}))
    res = c.verify()
    assert not res.ok


def test_ping_unauthenticated():
    c, t = make(lambda r: (401, {"success": False, "message": "unauthorized"}))
    out = c.ping()
    assert out["ok"] and "x-app-secret" not in t.requests[0].headers


def test_sync_missing_credentials():
    http, _ = make_client(route)
    c = BreetConnector({"app_id": APP_ID}, http=http)
    with pytest.raises(Exception):
        c.sync(SINCE, UNTIL)


def test_sync_dedupes_and_covers_all_kinds():
    c, _ = make()
    res = c.sync(SINCE, UNTIL)
    assert not res.errors
    assert len(res.events) == 3 + 3 + 2
    assert res.events == sorted(res.events, key=lambda e: e.ts)


def test_unsupported_kind():
    c, _ = make()
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.TRADE, SINCE, UNTIL))


def test_429_surfaces():
    from ceeledger_sources.core.errors import RateLimitError
    c, _ = make(lambda r: (429, {"message": "Too many requests. Please try again later."}))
    with pytest.raises(RateLimitError):
        list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
