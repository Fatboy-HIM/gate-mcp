"""Offline tests for the Luno connector.

Fixture shapes follow the response samples at luno.com/en/developers/api. The error body shape
({"error_code", "error"}) is NOT shown in the docs page we read and is an assumption."""
import binascii
import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import pytest

from ceeledger_sources.connectors.luno import CONNECTOR, LunoConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, UnsupportedError
from ceeledger_sources.core.http import HttpClient
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, FakeTransport, load_fixture

KEY_ID = "cnz2yjswbv3jd"                                   # example id from the Luno docs
KEY_SECRET = "0hydMZDb9HRR3Qq-iqALwZtXLkbLR4fWxtDZvkB9h4I"  # example secret from the Luno docs
EXPECTED_BASIC = "Basic Y256Mnlqc3didjNqZDowaHlkTVpEYjlIUlIzUXEtaXFBTHdadFhMa2JMUjRmV3h0RFp2a0I5aDRJ"  # `printf id:secret | base64`
SINCE = datetime(2023, 11, 1, tzinfo=timezone.utc)
UNTIL = datetime(2023, 12, 1, tzinfo=timezone.utc)
BASE = "https://api.luno.com"


def make(handler, **extra):
    t = FakeTransport(handler)
    c = LunoConnector({"api_key_id": KEY_ID, "api_key_secret": KEY_SECRET, **extra},
                      http=HttpClient(t, sleep=lambda s: None, max_retries=0), clock=lambda: FIXED_NOW)
    return c, t


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def path(req):
    return urlparse(req.url).path


def router(overrides=None):
    overrides = overrides or {}

    def h(req):
        p = path(req)
        if p in overrides:
            return overrides[p](req)
        if p == "/api/1/balance":
            return 200, load_fixture("luno", "balance.json")
        if p == "/api/exchange/1/markets":
            return 200, load_fixture("luno", "markets.json")
        if p == "/api/1/tickers":
            return 200, load_fixture("luno", "tickers.json")
        if p == "/api/1/listtrades":
            return 200, load_fixture("luno", "listtrades_xbtngn.json" if q(req)["pair"] == "XBTNGN"
                                     else "listtrades_empty.json")
        if p == "/api/exchange/1/transfers":
            name = {"237592692": "transfers_xbt.json", "237592700": "transfers_ngn.json"}.get(
                q(req)["account_id"], "transfers_empty.json")
            return 200, load_fixture("luno", name)
        return 404, {"error_code": "ErrNotFound", "error": "No result found"}

    return h


# ---------------------------------------------------------------- contract
def test_export_and_info():
    assert CONNECTOR is LunoConnector
    assert CONNECTOR.info.slug == "luno" and CONNECTOR.info.status == "fixture_tested"
    assert Kind.FIAT_DEPOSIT in CONNECTOR.info.supports and Kind.CONVERT not in CONNECTOR.info.supports
    assert registry.get("luno") is LunoConnector
    assert {f.name for f in CONNECTOR.info.auth_fields if f.secret} == {"api_key_secret"}


# ---------------------------------------------------------------- auth + read-only
def test_basic_auth_header_computed_independently():
    c, t = make(router())
    c.verify()
    auth = t.requests[0].headers["Authorization"]
    independent = "Basic " + binascii.b2a_base64(f"{KEY_ID}:{KEY_SECRET}".encode(), newline=False).decode()
    assert auth == independent == EXPECTED_BASIC


def test_public_endpoints_carry_no_credentials():
    c, t = make(router())
    c.ping()
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    for r in t.requests:
        if path(r) in ("/api/1/tickers", "/api/exchange/1/markets"):
            assert "Authorization" not in r.headers
        else:
            assert r.headers["Authorization"] == EXPECTED_BASIC


def test_only_get_and_no_write_endpoints():
    c, t = make(router())
    for k in sorted(c.info.supports, key=lambda k: k.value):
        list(c.fetch(k, SINCE, UNTIL))
    c.verify()
    assert t.requests
    forbidden = ("postorder", "marketorder", "stoporder", "/send", "/withdrawals", "/convert", "/move",
                 "/beneficiaries", "funding_address", "/accounts")
    for r in t.requests:
        assert r.method == "GET" and r.body is None
        assert r.url.startswith(BASE)
        assert not any(f in r.url for f in forbidden), r.url


def test_secret_never_in_url():
    c, t = make(router())
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert all(KEY_SECRET not in r.full_url and KEY_ID not in r.full_url for r in t.requests)


# ---------------------------------------------------------------- verify / ping
def test_ping_hits_public_tickers():
    c, t = make(router())
    assert c.ping()["ok"] is True
    assert path(t.requests[0]) == "/api/1/tickers"


def test_verify_ok_with_honest_warning():
    c, t = make(router())
    v = c.verify()
    assert v.ok and "4 wallets" in v.account_label
    assert v.permissions_found == ["Perm_R_Balance"]
    assert any("cannot prove" in w for w in v.warnings)
    assert len(t.requests) == 1 and path(t.requests[0]) == "/api/1/balance"


def test_verify_revoked_key():
    c, _ = make(lambda r: (401, load_fixture("luno", "error_401.json")))
    v = c.verify()
    assert not v.ok and "rejected" in v.message


def test_missing_permission_is_auth_error_in_fetch():
    c, _ = make(lambda r: (403, load_fixture("luno", "error_perm.json")))
    with pytest.raises(AuthError):
        list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))


# ---------------------------------------------------------------- trades
def test_pairs_limited_to_markets_where_both_wallets_exist():
    c, t = make(router())
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    pairs = [q(r)["pair"] for r in t.requests if path(r) == "/api/1/listtrades"]
    assert pairs == ["XBTNGN", "ETHNGN", "XBTZAR", "ETHXBT"]       # XBTEUR skipped: no EUR wallet


def test_trade_normalisation_ngn_quote_and_user_side():
    c, t = make(router())
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert [e.external_id for e in evs] == ["T-1001", "T-1002", "T-1003"]
    buy, sell, sell2 = evs
    assert (buy.kind, buy.side, buy.base_asset, buy.quote_asset) == (Kind.TRADE, Side.BUY, "BTC", "NGN")  # XBT -> BTC
    assert buy.base_qty == Decimal("0.01") and buy.quote_qty == Decimal("14995000.00")
    assert buy.price == Decimal("1499500000.00")
    assert (buy.fee_asset, buy.fee_qty) == ("BTC", Decimal("0.000025"))
    assert (sell.side, sell.fee_asset, sell.fee_qty) == (Side.SELL, "NGN", Decimal("19000.00"))
    # is_buy=True only says the TAKER was a bidder; the user's own order was an ASK -> SELL
    assert sell2.raw["is_buy"] is True and sell2.side is Side.SELL
    assert buy.ts == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
    assert buy.raw["pair"] == "XBTNGN" and buy.raw["trade_id"] == "T-1001"
    first = q([r for r in t.requests if path(r) == "/api/1/listtrades"][0])
    assert first["since"] == str(int(SINCE.timestamp() * 1000)) and first["before"] == str(int(UNTIL.timestamp() * 1000))
    assert first["limit"] == "1000"


def test_trade_pagination_with_after_seq():
    row = load_fixture("luno", "listtrades_xbtngn.json")["trades"][0]
    page1 = [{**row, "trade_id": f"P{i}", "sequence": i, "timestamp": 1700000000000 + i} for i in range(1, 1001)]
    page2 = [{**row, "trade_id": "P1001", "sequence": 1001, "timestamp": 1700000002000}]
    calls = []

    def lt(req):
        qq = q(req)
        if qq["pair"] != "XBTNGN":
            return 200, load_fixture("luno", "listtrades_empty.json")
        calls.append(qq)
        if "after_seq" not in qq:
            return 200, {"trades": page1}
        assert qq["after_seq"] == "1001"
        return 200, {"trades": page2}

    c, _ = make(router({"/api/1/listtrades": lt}), pairs="XBTNGN")
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert len(evs) == 1001 and len(calls) == 2


def test_pairs_credential_overrides_discovery():
    c, t = make(router(), pairs="xbtngn")
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert [q(r)["pair"] for r in t.requests if path(r) == "/api/1/listtrades"] == ["XBTNGN"]
    assert not any(path(r) in ("/api/exchange/1/markets", "/api/1/balance") for r in t.requests)


# ---------------------------------------------------------------- transfers
def test_crypto_deposit_and_withdrawal():
    c, t = make(router())
    dep = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    wd = list(c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL))
    assert [e.external_id for e in dep] == ["800001"] and [e.external_id for e in wd] == ["800002"]
    d, w = dep[0], wd[0]
    assert (d.kind, d.base_asset, d.base_qty) == (Kind.DEPOSIT, "BTC", Decimal("0.02"))
    assert d.tx_hash.startswith("fe4d4962") and d.account_id == "237592692"
    assert (w.kind, w.base_qty, w.fee_asset, w.fee_qty) == (Kind.WITHDRAWAL, Decimal("0.003"), "BTC", Decimal("0.00005"))
    # crypto kinds never touch fiat wallets
    accts = {q(r)["account_id"] for r in t.requests if path(r) == "/api/exchange/1/transfers"}
    assert accts == {"237592692", "237592722"}                    # XBT + ETH wallets only


def test_fiat_ngn_deposit_and_withdrawal():
    c, _ = make(router())
    dep = list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    wd = list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))
    assert [(e.kind, e.base_asset, e.base_qty) for e in dep] == [(Kind.FIAT_DEPOSIT, "NGN", Decimal("50000.00"))]
    assert [(e.kind, e.base_qty, e.fee_qty) for e in wd] == [(Kind.FIAT_WITHDRAWAL, Decimal("20000.00"), Decimal("50.00"))]
    assert dep[0].quote_asset == "NGN" and dep[0].tx_hash is None
    assert dep[0].ts == datetime.fromtimestamp(1700010000, tz=timezone.utc)


def test_transfer_window_filter():
    c, _ = make(router())
    evs = list(c.fetch(Kind.FIAT_DEPOSIT, datetime(2023, 11, 20, tzinfo=timezone.utc), UNTIL))
    assert evs == []                                              # 2023-11-14 is before the window


def test_transfer_pagination_by_before():
    page1 = [{"amount": "1.00", "created_at": 1700000000000 + i * 1000, "fee": "0.00", "id": f"n{i}",
              "inbound": True, "transaction_id": ""} for i in range(1000, 0, -1)]
    page2 = [{"amount": "2.00", "created_at": 1699999000000, "fee": "0.00", "id": "older", "inbound": True,
              "transaction_id": ""}]
    seen_before = []

    def tr(req):
        qq = q(req)
        if qq["account_id"] != "237592700":
            return 200, load_fixture("luno", "transfers_empty.json")
        seen_before.append(qq["before"])
        return 200, {"transfers": page1} if qq["before"] == "0" else {"transfers": page2}

    c, _ = make(router({"/api/exchange/1/transfers": tr}))
    evs = list(c.fetch(Kind.FIAT_DEPOSIT, datetime(2023, 11, 1, tzinfo=timezone.utc), UNTIL))
    assert len(evs) == 1001
    assert seen_before == ["0", str(1700000000000 + 1000)]        # oldest created_at of page 1


# ---------------------------------------------------------------- errors / decimals / sync
def test_api_error_carries_luno_code():
    c, _ = make(lambda r: (400, load_fixture("luno", "error_args.json")))
    with pytest.raises(ApiError) as ei:
        list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert ei.value.code == "ErrInvalidArguments" and ei.value.status == 400


def test_unsupported_kind():
    c, _ = make(router())
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.CONVERT, SINCE, UNTIL))


def test_sync_end_to_end_decimal_utc_and_dedupe():
    c, _ = make(router())
    res = c.sync(SINCE, UNTIL)
    assert not res.errors
    kinds = {e.kind for e in res.events}
    assert kinds == {Kind.TRADE, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL}
    assert len(res.events) == len({e.dedupe_key for e in res.events}) == 7
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)
    for e in res.events:
        assert e.ts.utcoffset().total_seconds() == 0
        assert isinstance(e.base_qty, Decimal)
        assert not any(isinstance(v, float) for v in e.to_dict().values())
    assert set(res.coverage) == {k.value for k in c.info.supports}
