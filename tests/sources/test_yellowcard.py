import base64
import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import yellowcard as yc
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, SourceError
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, load_fixture, make_client

CREDS = {"api_key": "ak_test_123", "api_secret": "s3cr3t-value"}
UTC = timezone.utc
SINCE = datetime(2026, 4, 1, tzinfo=UTC)
UNTIL = datetime(2026, 5, 1, tzinfo=UTC)


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def connector(handler, **kw):
    http, transport = make_client(handler)
    c = yc.CONNECTOR(kw.pop("creds", CREDS), http=http, clock=lambda: FIXED_NOW, **kw)
    return c, transport


@pytest.fixture(autouse=True)
def small_pages(monkeypatch):
    monkeypatch.setattr(yc, "_PAGE_SIZE", 2)


def router(**routes):
    """routes: path -> callable(query_dict) -> (status, body)."""
    def handler(req):
        path = req.url.split("yellowcard.io", 1)[1]
        return routes[path](q(req))
    return handler


# ---------------------------------------------------------------- registry / metadata
def test_registry_and_info():
    assert registry.discover()["yellowcard"] is yc.YellowCardConnector
    info = yc.CONNECTOR.info
    assert info.slug == "yellowcard" and info.status == "fixture_tested" and info.ip_whitelist == "required"
    assert info.required_permissions == ("API read",)
    assert next(f for f in info.auth_fields if f.name == "api_secret").secret


# ---------------------------------------------------------------- signing, computed independently
def test_signature_matches_documented_scheme():
    c, t = connector(lambda r: (200, load_fixture("yellowcard", "account.json")))
    c.verify()
    req = t.requests[0]
    # documented scheme: ISO8601 timestamp + full path (with /business, no query) + upper-case method;
    # no body hash for GET; HMAC-SHA256 keyed with the API secret, base64 (standard alphabet)
    timestamp = "2023-11-14T22:13:20.123Z"
    assert req.headers["X-YC-Timestamp"] == timestamp
    h = hmac.new(CREDS["api_secret"].encode(), digestmod=hashlib.sha256)
    h.update(timestamp.encode())
    h.update(b"/business/account")
    h.update(b"GET")
    expected = base64.b64encode(h.digest()).decode()
    assert req.headers["Authorization"] == f"YcHmacV1 {CREDS['api_key']}:{expected}"
    assert req.url == "https://api.yellowcard.io/business/account"


def test_signature_ignores_query_string():
    seen = []

    def handler(req):
        seen.append(req)
        return 200, {"payments": []}

    c, _ = connector(handler)
    list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))
    req = seen[0]
    assert req.query  # a query was sent...
    ts = req.headers["X-YC-Timestamp"]
    mac = hmac.new(CREDS["api_secret"].encode(), (ts + "/business/sends/" + "GET").encode(), hashlib.sha256)
    assert req.headers["Authorization"].endswith(base64.b64encode(mac.digest()).decode())  # ...but not signed


def test_sandbox_environment_switches_base_url():
    c, t = connector(lambda r: (200, {"accounts": []}), creds={**CREDS, "environment": "sandbox"})
    c.verify()
    assert t.requests[0].url == "https://sandbox.api.yellowcard.io/business/account"


# ---------------------------------------------------------------- ping / verify
def test_ping_treats_generic_401_as_reachable():
    c, t = connector(lambda r: (401, load_fixture("yellowcard", "error_401.json")))
    assert c.ping()["ok"] is True
    assert "Authorization" not in t.requests[0].headers


def test_ping_ok_on_200():
    c, _ = connector(lambda r: (200, {}))
    assert c.ping()["ok"] is True


def test_verify_ok_reports_read_only_warning():
    c, _ = connector(lambda r: (200, load_fixture("yellowcard", "account.json")))
    res = c.verify()
    assert res.ok and not res.risky_permissions
    assert "NGN" in res.account_label and "USD" in res.account_label
    assert any("API read only" in w for w in res.warnings)
    assert "s3cr3t" not in res.account_label + res.message


def test_verify_bad_key_raises_auth_error():
    c, _ = connector(lambda r: (401, load_fixture("yellowcard", "error_401.json")))
    with pytest.raises(AuthError):
        c.verify()


def test_missing_credentials_blocks_sync():
    c, _ = connector(lambda r: (200, {}), creds={"api_key": "x"})
    with pytest.raises(SourceError):
        c.sync(SINCE, UNTIL)


def test_api_error_carries_code():
    c, _ = connector(lambda r: (400, load_fixture("yellowcard", "error_400.json")))
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    assert ei.value.code == "ValidationError" and ei.value.status == 400


# ---------------------------------------------------------------- sends: pagination + normalisation
def sends_handler(query):
    page = "sends_page1.json" if "startAt" not in query else "sends_page2.json"
    return 200, load_fixture("yellowcard", page)


def test_sends_pagination_and_params():
    c, t = connector(router(**{"/business/sends/": sends_handler}))
    evs = list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))
    assert [e.external_id[:8] for e in evs] == ["ba7d68a4", "c1d2e3f4", "d4e5f6a7"]
    assert len(t.requests) == 2
    first, second = q(t.requests[0]), q(t.requests[1])
    assert first["startDate"] == "2026-04-01T00:00:00.000Z" and first["endDate"] == "2026-05-01T00:00:00.000Z"
    assert first["perPage"] == "2" and first["orderBy"] == "asc" and first["rangeBy"] == "createdAt"
    assert "startAt" not in first and second["startAt"] == "2"


def test_send_normalisation_ngn_bank_payout():
    c, _ = connector(router(**{"/business/sends/": sends_handler}))
    ev = next(iter(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL)))
    assert ev.kind is Kind.FIAT_WITHDRAWAL and ev.source == "yellowcard"
    assert ev.external_id == "ba7d68a4-9fab-51f7-b56c-985d335bd709"
    assert ev.ts == datetime(2026, 4, 12, 9, 15, 30, tzinfo=UTC)
    assert ev.base_asset == "NGN" and ev.base_qty == Decimal("160000.5")
    assert ev.quote_asset == "USD" and ev.quote_qty == Decimal("100")
    assert ev.fee_asset == "USD" and ev.fee_qty == Decimal("2.25")
    assert all(isinstance(x, Decimal) for x in (ev.base_qty, ev.quote_qty, ev.fee_qty))
    assert ev.status == "completed"
    assert ev.counterparty == "Chidi Okonkwo"
    assert ev.payment_method == "Bank Transfer (First Bank of Nigeria)"
    assert ev.payment_reference == "Invoice 42 settlement"        # destination.memo is the narration
    assert ev.address == "0123456789"
    assert ev.raw["sessionId"] == "sess_9f2c1a" and ev.raw["sequenceId"] == "INV-2026-00042"


def test_send_reference_fallbacks_and_status_mapping():
    c, _ = connector(router(**{"/business/sends/": sends_handler}))
    evs = {e.external_id[:8]: e for e in c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL)}
    assert evs["c1d2e3f4"].status == "failed" and evs["c1d2e3f4"].payment_reference == "PAYOUT-0002"
    assert evs["d4e5f6a7"].status == "pending"                     # pending_provider is not final
    assert evs["d4e5f6a7"].payment_method == "Mobile Money (M-Pesa)"
    assert evs["d4e5f6a7"].base_asset == "KES"


def test_send_session_id_used_when_no_memo():
    rec = load_fixture("yellowcard", "sends_page1.json")["payments"][0]
    rec["destination"].pop("memo")
    c, _ = connector(lambda r: (200, {"payments": [rec]}))
    assert next(iter(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))).payment_reference == "sess_9f2c1a"


def test_windows_cover_range_without_gaps():
    c, t = connector(lambda r: (200, {"payments": []}))
    list(c.fetch(Kind.FIAT_WITHDRAWAL, datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 3, 15, tzinfo=UTC)))
    spans = [(q(r)["startDate"], q(r)["endDate"]) for r in t.requests]
    assert len(spans) == 3
    assert spans[0][0] == "2026-01-01T00:00:00.000Z" and spans[-1][1] == "2026-03-15T00:00:00.000Z"
    assert all(spans[i][1] == spans[i + 1][0] for i in range(len(spans) - 1))


def test_events_outside_range_are_dropped():
    c, _ = connector(router(**{"/business/sends/": sends_handler}))
    evs = list(c.fetch(Kind.FIAT_WITHDRAWAL, datetime(2026, 4, 13, tzinfo=UTC), datetime(2026, 4, 14, tzinfo=UTC)))
    assert [e.external_id[:8] for e in evs] == ["c1d2e3f4"]


def test_off_by_one_in_offset_is_deduped():
    """If the server treats startAt as 1-based, the last item of page 1 repeats on page 2."""
    p1 = load_fixture("yellowcard", "sends_page1.json")
    p2 = {"payments": [p1["payments"][1], load_fixture("yellowcard", "sends_page2.json")["payments"][0]]}

    def h(query):
        return 200, (p1 if "startAt" not in query else p2)

    c, _ = connector(router(**{"/business/sends/": h}))
    assert len(list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))) == 3


# ---------------------------------------------------------------- receives
def receives_handler(query):
    page = "receives_page1.json" if "startAt" not in query else "receives_page2.json"
    return 200, load_fixture("yellowcard", page)


def test_receive_normalisation_and_narration_reference():
    c, _ = connector(router(**{"/business/receives/": receives_handler}))
    evs = list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    assert len(evs) == 3
    ev = evs[0]
    assert ev.kind is Kind.FIAT_DEPOSIT and ev.base_asset == "NGN" and ev.base_qty == Decimal("80000")
    assert ev.quote_asset == "USD" and ev.quote_qty == Decimal("50")
    assert ev.fee_qty == Decimal("1.1")
    assert ev.payment_reference == "TX-NGN-001"                    # code the payer puts in the bank narration
    assert ev.counterparty == "Chidi Okonkwo" and ev.payment_method == "Bank Transfer (FIRSTBANK)"
    assert evs[1].status == "failed" and evs[2].status == "pending"


# ---------------------------------------------------------------- custody + conversions
def custody_handler(query):
    return 200, load_fixture("yellowcard", "transactions_page2.json" if "cursor" in query else "transactions_page1.json")


def test_custody_cursor_pagination_and_kind_split():
    c, t = connector(router(**{"/business/transactions": custody_handler}))
    w = list(c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL))
    d = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    tr = list(c.fetch(Kind.TRANSFER, SINCE, UNTIL))
    assert len(t.requests) == 2                                    # fetched once, cached for the other kinds
    assert q(t.requests[1])["cursor"] == "eyJpZCI6IjEyMzkyMjdkIn0="
    assert q(t.requests[0])["startDate"] == "2026-04-01" and q(t.requests[0])["pageSize"] == "2"
    assert [e.external_id[:8] for e in w] == ["c9a1e4f2"] and [e.external_id[:8] for e in d] == ["e1a1e4f2"]
    assert [e.status for e in tr] == ["pending"]
    ev = w[0]
    assert ev.base_asset == "USDT" and ev.base_qty == Decimal("250.5") and ev.network == "TRC20"
    assert ev.tx_hash.startswith("3c9e5a2f") and ev.address == "TJb4mV7nQ2xK9pR3sD6yH1cG8fL5wZ0aB7"
    assert d[0].address == "TQ5NMqJjxvhjEqZ3S8f8k2W7cVn4bXpLmR"


def test_conversions_cursor_and_sides():
    def h(query):
        return 200, load_fixture("yellowcard", "conversions_page2.json" if "cursor" in query else "conversions_page1.json")

    c, t = connector(router(**{"/business/conversions": h}))
    evs = list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    assert len(evs) == 2 and q(t.requests[1])["cursor"] == "cur2"
    buy, sell = evs
    assert buy.side is Side.BUY and buy.base_asset == "USDT" and buy.base_qty == Decimal("999.5")
    assert buy.quote_asset == "USD" and buy.quote_qty == Decimal("1000") and buy.status == "completed"
    assert sell.side is Side.SELL and sell.base_asset == "USDT" and sell.quote_asset == "USD" and sell.status == "failed"
    assert q(t.requests[0])["dateFrom"] == "2026-04-01T00:00:00.000Z"


# ---------------------------------------------------------------- full sync, read-only guarantee
def test_full_sync_only_issues_get_requests():
    def handler(req):
        path = req.url.split("yellowcard.io", 1)[1]
        query = q(req)
        if path == "/business/sends/":
            return sends_handler(query)
        if path == "/business/receives/":
            return receives_handler(query)
        if path == "/business/transactions":
            return custody_handler(query)
        if path == "/business/conversions":
            return 200, load_fixture("yellowcard", "conversions_page2.json" if "cursor" in query else "conversions_page1.json")
        raise AssertionError(path)

    c, t = connector(handler)
    res = c.sync(SINCE, UNTIL)
    assert not res.errors
    assert {r.method for r in t.requests} == {"GET"}
    assert all(r.body is None for r in t.requests)
    assert len(res.events) == 3 + 3 + 3 + 2
    assert res.events == sorted(res.events, key=lambda e: e.ts)
    assert all(e.source == "yellowcard" and e.ts.tzinfo is not None for e in res.events)
    d = res.events[0].to_dict(include_raw=True)                    # serialisable: decimals as strings
    assert isinstance(d["base_qty"], str)


def test_one_failing_kind_does_not_lose_others():
    def handler(req):
        path = req.url.split("yellowcard.io", 1)[1]
        if path == "/business/transactions":
            return 400, load_fixture("yellowcard", "error_400.json")
        if path == "/business/sends/":
            return sends_handler(q(req))
        return 200, {"collections": [], "conversions": []}

    c, _ = connector(handler)
    res = c.sync(SINCE, UNTIL)
    assert "deposit" in res.errors and "withdrawal" in res.errors and "transfer" in res.errors
    assert len(res.events) == 3


def test_secret_never_in_request_url_or_errors():
    c, t = connector(lambda r: (400, load_fixture("yellowcard", "error_400.json")))
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    assert CREDS["api_secret"] not in str(ei.value)
    assert CREDS["api_secret"] not in t.requests[0].full_url
    assert CREDS["api_secret"] not in "".join(t.requests[0].headers.values())
