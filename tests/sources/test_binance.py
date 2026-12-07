"""Binance connector tests. Fully offline; fixtures are shaped from the official docs' example responses."""
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import binance as bn
from ceeledger_sources.connectors.binance import BinanceConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import AuthError, RateLimitError, SourceError
from ceeledger_sources.core.http import HttpClient, HttpResponse
from ceeledger_sources.core.models import Kind, Side

from .conftest import FIXED_NOW, FakeTransport, load_fixture, make_client

SLUG = "binance"
CREDS = {"api_key": "TESTKEY", "api_secret": "TESTSECRET"}
UTC = timezone.utc
SINCE = datetime(2023, 11, 1, tzinfo=UTC)
UNTIL = datetime(2023, 11, 20, tzinfo=UTC)

# Binance docs (Request Security > SIGNED example): the payload and the hex digest printed there.
# The page prints `-hmac "YOUR_SECRET_KEY"` but the printed digests reproduce with the long-standing public docs
# example secret below (verified independently in this test), so that is what we use.
DOCS_SECRET = "NhqPtmdSJYdKjVHjA7PZj4Mge3R5YNiP1e3UZjInClVN65XAbvqqM6A7H5fATj0j"
DOCS_PAYLOAD_ASCII = ("symbol=LTCBTC&side=BUY&type=LIMIT&timeInForce=GTC&quantity=1&price=0.1"
                      "&recvWindow=5000&timestamp=1499827319559")
DOCS_SIG_ASCII = "c8db56825ae71d6d79447849e617115f4a920fa2acdcab2b053c4b2838bd6b71"
DOCS_PAYLOAD_NON_ASCII = ("symbol=%EF%BC%91%EF%BC%92%EF%BC%93%EF%BC%94%EF%BC%95%EF%BC%96&side=BUY&type=LIMIT"
                          "&timeInForce=GTC&quantity=1&price=0.1&recvWindow=5000&timestamp=1499827319559")
DOCS_SIG_NON_ASCII = "e1353ec6b14d888f1164ae9af8228a3dbd508bc82eb867db8ab6046442f33ef3"


def fx(name):
    return load_fixture(SLUG, name)


def qs(req):
    return {k: v[0] for k, v in parse_qs(req.query, keep_blank_values=True).items()}


def path_of(req):
    return req.url.replace("https://api.binance.com", "")


class Router:
    """Answers by path; per-path overrides can be a value or a callable(req) -> (status, body)."""

    def __init__(self, **routes):
        self.routes = {
            bn.P_TIME: fx("time.json"),
            bn.P_EXCHANGE_INFO: fx("exchange_info.json"),
            bn.P_ACCOUNT: fx("account.json"),
            bn.P_API_RESTRICTIONS: fx("api_restrictions_readonly.json"),
            bn.P_MY_TRADES: [],
            bn.P_C2C: fx("c2c_empty.json"),
            bn.P_DEPOSITS: [],
            bn.P_WITHDRAWALS: [],
            bn.P_FIAT_ORDERS: {"code": "000000", "message": "success", "data": [], "total": 0, "success": True},
            bn.P_CONVERT: {"list": [], "moreData": False},
        }
        self.routes.update({getattr(bn, k): v for k, v in routes.items()})

    def __call__(self, req):
        r = self.routes[path_of(req)]
        if callable(r):
            return r(req)
        return 200, r


def make(handler, **kw):
    http, transport = make_client(handler)
    c = BinanceConnector(CREDS, http=http, clock=lambda: FIXED_NOW, sleep=lambda s: None, **kw)
    return c, transport


# ------------------------------------------------------------------------------ signing
def test_docs_signature_examples_reproduce_independently():
    for payload, sig in ((DOCS_PAYLOAD_ASCII, DOCS_SIG_ASCII), (DOCS_PAYLOAD_NON_ASCII, DOCS_SIG_NON_ASCII)):
        assert hmac.new(DOCS_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest() == sig


def test_connector_builds_exactly_the_docs_signed_query():
    c, _ = make(Router())
    c.credentials["api_secret"] = DOCS_SECRET
    ascii_params = {"symbol": "LTCBTC", "side": "BUY", "type": "LIMIT", "timeInForce": "GTC", "quantity": 1, "price": "0.1"}
    assert c.build_signed_query(ascii_params, 1499827319559) == f"{DOCS_PAYLOAD_ASCII}&signature={DOCS_SIG_ASCII}"
    # non-ASCII symbol is percent-encoded before signing (Binance enforces this)
    full_width = {**ascii_params, "symbol": "１２３４５６"}
    assert c.build_signed_query(full_width, 1499827319559) == f"{DOCS_PAYLOAD_NON_ASCII}&signature={DOCS_SIG_NON_ASCII}"


def test_signed_request_with_fixed_clock_headers_and_signature():
    c, t = make(Router())
    c.verify()
    req = t.requests[0]
    assert path_of(req) == bn.P_API_RESTRICTIONS
    assert req.method == "GET" and req.body is None
    assert req.headers["X-MBX-APIKEY"] == "TESTKEY"
    payload, _, sig = req.query.rpartition("&signature=")
    assert payload == "recvWindow=5000&timestamp=1700000000123"
    assert sig == hmac.new(b"TESTSECRET", payload.encode(), hashlib.sha256).hexdigest()
    assert "TESTSECRET" not in req.full_url and "TESTSECRET" not in json.dumps(req.headers)


def test_spaces_are_percent_20_not_plus():
    assert BinanceConnector.encode_params([("a", "x y"), ("b", "c&d")]) == "a=x%20y&b=c%26d"


# ------------------------------------------------------------------------------ ping / verify
def test_ping_is_unsigned_and_reports_skew():
    c, t = make(Router())
    out = c.ping()
    req = t.requests[0]
    assert path_of(req) == bn.P_TIME and req.query == "" and "X-MBX-APIKEY" not in req.headers
    assert out["serverTime"] == 1499827319559 and out["ok"] is True
    assert out["clock_skew_ms"] == 1499827319559 - 1700000000123


def test_verify_readonly_key_ok_and_single_authenticated_call():
    c, t = make(Router())
    v = c.verify()
    assert v.ok and v.risky_permissions == [] and "reading" in v.permissions_found
    assert len(t.requests) == 1


def test_verify_flags_withdraw_trade_and_transfer_as_risky():
    c, _ = make(Router(P_API_RESTRICTIONS=fx("api_restrictions_risky.json")))
    v = c.verify()
    assert v.ok
    assert set(v.risky_permissions) == {"withdrawals", "spot_margin_trading", "internal_transfer"}
    assert any("read-only key" in w for w in v.warnings)
    assert any("IP restriction" in w for w in v.warnings)


def test_verify_without_reading_is_not_ok():
    c, _ = make(Router(P_API_RESTRICTIONS=fx("api_restrictions_noread.json")))
    v = c.verify()
    assert not v.ok and any("Enable Reading" in w for w in v.warnings)


def test_verify_bad_key_returns_failure_without_leaking_secret():
    c, _ = make(Router(P_API_RESTRICTIONS=lambda r: (400, fx("error_2015.json"))))
    v = c.verify()
    assert not v.ok and "2015" in v.message
    assert "TESTSECRET" not in v.message


def test_verify_falls_back_to_account_flags_when_restrictions_unavailable():
    c, t = make(Router(P_API_RESTRICTIONS=lambda r: (400, {"code": -1000, "msg": "boom"})))
    v = c.verify()
    assert v.ok and set(v.risky_permissions) == {"spot_trading", "withdrawals"}
    assert [path_of(r) for r in t.requests] == [bn.P_API_RESTRICTIONS, bn.P_ACCOUNT]


def test_verify_missing_credentials():
    http, _ = make_client(Router())
    c = BinanceConnector({"api_key": "k"}, http=http)
    assert not c.verify().ok


# ------------------------------------------------------------------------------ errors
def test_error_mapping_1022_is_auth_error():
    c, _ = make(Router(P_ACCOUNT=lambda r: (400, fx("error_1022.json"))))
    with pytest.raises(AuthError):
        c._get(bn.P_ACCOUNT)


def test_418_ip_ban_raises_rate_limit():
    http = HttpClient(_Hdr(418, {"Retry-After": "120"}, "{}"), sleep=lambda s: None, max_retries=0)
    c = BinanceConnector(CREDS, http=http, clock=lambda: FIXED_NOW, sleep=lambda s: None)
    with pytest.raises(RateLimitError) as ei:
        c.ping()
    assert ei.value.retry_after == 120.0


def test_451_region_block_has_clear_message():
    c, _ = make(Router(P_TIME=lambda r: (451, "Service unavailable from a restricted location")))
    with pytest.raises(SourceError, match="region"):
        c.ping()


def test_clock_skew_retries_once_with_server_offset():
    calls = {"n": 0}

    def acct(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return 400, fx("error_1021.json")
        return 200, fx("api_restrictions_readonly.json")

    c, t = make(Router(P_API_RESTRICTIONS=acct))
    assert c.verify().ok
    paths = [path_of(r) for r in t.requests]
    assert paths == [bn.P_API_RESTRICTIONS, bn.P_TIME, bn.P_API_RESTRICTIONS]
    ts2 = int(qs(t.requests[2])["timestamp"])
    assert ts2 == 1499827319559  # server time offset applied (fixed clock offset cancels out)


def test_persistent_clock_skew_gives_actionable_auth_error():
    c, _ = make(Router(P_API_RESTRICTIONS=lambda r: (400, fx("error_1021.json"))))
    v = c.verify()
    assert not v.ok and "clock" in v.message.lower()


class _Hdr:
    def __init__(self, status, headers, text):
        self.resp = HttpResponse(status, headers, text)

    def send(self, req, timeout):
        return self.resp


# ------------------------------------------------------------------------------ spot trades
def trades_router(pages):
    def h(req):
        q = qs(req)
        if q["symbol"] != "BNBUSDT":
            return 200, []
        return 200, pages.get(int(q["fromId"]), [])
    return h


def test_spot_trades_discovery_pagination_side_fees_and_decimals():
    p1, p2 = fx("my_trades_bnbusdt_p1.json"), fx("my_trades_bnbusdt_p2.json")
    pages = {0: p1, 28459: p2}
    c, t = make(Router(P_MY_TRADES=trades_router(pages)))
    c.TRADES_PAGE_LIMIT = 2   # force a second page
    evs = list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert [e.external_id for e in evs] == ["BNBUSDT:28457", "BNBUSDT:28458", "BNBUSDT:28459"]
    buy, sell, tiny = evs
    assert buy.side is Side.BUY and sell.side is Side.SELL
    assert (buy.base_asset, buy.quote_asset) == ("BNB", "USDT")
    assert buy.base_qty == Decimal("12.00000000") and buy.price == Decimal("4.00000100")
    assert buy.fee_asset == "BNB" and buy.fee_qty == Decimal("0.01000000")
    assert sell.fee_asset == "USDT" and sell.fee_qty == Decimal("0.04950000")
    assert tiny.base_qty == Decimal("0.12345678") and tiny.quote_qty == Decimal("37.04999998")
    assert all(isinstance(e.base_qty, Decimal) for e in evs)
    assert buy.ts == datetime(2023, 11, 1, 12, tzinfo=UTC) and buy.raw["orderId"] == 100234 + 28457
    trade_reqs = [qs(r) for r in t.requests if path_of(r) == bn.P_MY_TRADES]
    # BNB is held (balances) -> BNBUSDT, BNBBTC scanned; USDT is only a quote so USDCUSDT/BTCUSDT are not
    assert sorted({q["symbol"] for q in trade_reqs}) == ["BNBBTC", "BNBUSDT"]
    bnbusdt = [q for q in trade_reqs if q["symbol"] == "BNBUSDT"]
    assert [q["fromId"] for q in bnbusdt] == ["0", "28459"]      # fromId advances past the last id
    assert all(q["limit"] == "2" for q in bnbusdt)


def test_spot_symbol_discovery_uses_balances_and_wallet_history():
    seen = []

    def h(req):
        seen.append(qs(req)["symbol"])
        return 200, []

    dep = [{"id": "1", "amount": "1", "coin": "ETH", "network": "ETH", "status": 1, "txId": "0x1",
            "insertTime": 1698850000000, "address": "0xabc"}]
    c, _ = make(Router(P_MY_TRADES=h, P_DEPOSITS=dep))
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    # balances: BNB, USDT (base of USDCUSDT? no: USDT is not a base here); deposit hint: ETH
    assert sorted(seen) == ["BNBBTC", "BNBUSDT", "ETHUSDT"]


def test_explicit_symbols_override_skips_discovery():
    seen = []

    def h(req):
        seen.append(qs(req)["symbol"])
        return 200, []

    http, t = make_client(Router(P_MY_TRADES=h))
    c = BinanceConnector({**CREDS, "symbols": "btcusdt, ethusdt, FAKEPAIR"}, http=http, clock=lambda: FIXED_NOW,
                         sleep=lambda s: None)
    list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert seen == ["BTCUSDT", "ETHUSDT"]
    assert not any(path_of(r) in (bn.P_ACCOUNT, bn.P_DEPOSITS) for r in t.requests)
    assert any("FAKEPAIR" in w for w in c.warnings)


def test_spot_trades_respect_since_until():
    pages = {0: fx("my_trades_bnbusdt_p1.json") + fx("my_trades_bnbusdt_p2.json")}
    c, _ = make(Router(P_MY_TRADES=trades_router(pages)))
    got = list(c.fetch(Kind.TRADE, datetime(2023, 11, 2, tzinfo=UTC), datetime(2023, 11, 3, tzinfo=UTC)))
    assert [e.external_id for e in got] == ["BNBUSDT:28458"]


# ------------------------------------------------------------------------------ P2P
def c2c_router(req):
    q = qs(req)
    return 200, fx("c2c_buy.json") if q["tradeType"] == "BUY" else fx("c2c_sell.json")


def test_p2p_buy_vs_sell_direction_and_fields():
    c, t = make(Router(P_C2C=c2c_router))
    evs = list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    by_id = {e.external_id: e for e in evs}
    buy = by_id["20219644646554779648"]
    sell = by_id["20219644646554780001"]
    assert buy.kind is Kind.P2P_ORDER and buy.side is Side.BUY and sell.side is Side.SELL
    assert (buy.base_asset, buy.quote_asset) == ("USDT", "NGN")
    assert buy.base_qty == Decimal("500.00000000") and buy.quote_qty == Decimal("775000.00000000")
    assert buy.price == Decimal("1550.00")
    assert buy.counterparty == "Ade***" and buy.payment_method == "Bank Transfer"
    assert buy.payment_reference == "20219644646554779648" and buy.status == "completed"
    assert sell.fee_qty == Decimal("0.20050000") and sell.fee_asset == "USDT"
    assert by_id["20219644646554779700"].status == "cancelled"
    # both directions requested explicitly on every window
    types = {qs(r)["tradeType"] for r in t.requests if path_of(r) == bn.P_C2C}
    assert types == {"BUY", "SELL"}


def test_p2p_windows_never_exceed_30_days_and_cover_range():
    c, t = make(Router())
    since, until = datetime(2023, 6, 1, tzinfo=UTC), datetime(2023, 8, 15, tzinfo=UTC)   # 75 days
    list(c.fetch(Kind.P2P_ORDER, since, until))
    buy_calls = [qs(r) for r in t.requests if path_of(r) == bn.P_C2C and qs(r)["tradeType"] == "BUY"]
    assert len(buy_calls) == 3
    spans = [(int(q["startTimestamp"]), int(q["endTimestamp"])) for q in buy_calls]
    assert spans[0][0] == int(since.timestamp() * 1000)
    assert all((e - s) <= 30 * 86400 * 1000 for s, e in spans)
    assert spans[1][0] == spans[0][1] + 1      # contiguous, no overlap, no gap
    assert spans[-1][1] == int(until.timestamp() * 1000) - 1


def test_p2p_pagination_follows_pages_until_total():
    def mk(i):
        return {"orderNumber": f"N{i}", "tradeType": "BUY", "asset": "USDT", "fiat": "NGN", "amount": "1",
                "totalPrice": "1500", "unitPrice": "1500", "orderStatus": "COMPLETED",
                "createTime": 1698840000000 + i * 1000, "commission": "0", "counterPartNickName": "x",
                "payMethodName": "OPay"}

    def h(req):
        q = qs(req)
        if q["tradeType"] == "SELL":
            return 200, fx("c2c_empty.json")
        page = int(q["page"])
        assert q["rows"] == "100"
        rows = [mk(i) for i in range((page - 1) * 100, min(page * 100, 230))]
        return 200, {"code": "000000", "message": "success", "data": rows, "total": 230, "success": True}

    c, t = make(Router(P_C2C=h))
    evs = list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    assert len(evs) == 230 and len({e.external_id for e in evs}) == 230
    assert [qs(r)["page"] for r in t.requests if path_of(r) == bn.P_C2C and qs(r)["tradeType"] == "BUY"] == ["1", "2", "3"]


def test_p2p_envelope_failure_raises():
    c, _ = make(Router(P_C2C={"code": "100001", "message": "denied", "success": False}))
    with pytest.raises(SourceError):
        list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))


# ------------------------------------------------------------------------------ deposits / withdrawals
def test_deposit_normalisation_and_status():
    c, _ = make(Router(P_DEPOSITS=fx("deposits.json")))
    evs = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert [e.status for e in evs] == ["completed", "pending"]
    d = evs[0]
    assert d.kind is Kind.DEPOSIT and d.external_id == "769800519366885376" and d.base_asset == "BNB"
    assert d.base_qty == Decimal("0.001") and d.network == "BNB" and d.tx_hash.startswith("98A3EA")
    assert d.address.startswith("bnb136")
    assert d.ts == datetime.fromtimestamp(1698850000, tz=UTC)


def test_withdrawal_normalisation_fee_and_utc_time():
    c, _ = make(Router(P_WITHDRAWALS=fx("withdrawals.json")))
    evs = list(c.fetch(Kind.WITHDRAWAL, SINCE, UNTIL))
    w, failed = evs
    assert w.kind is Kind.WITHDRAWAL and w.base_qty == Decimal("8.91000000") and w.fee_qty == Decimal("0.004")
    assert w.fee_asset == "USDT" and w.ts == datetime(2023, 11, 2, 11, 12, 2, tzinfo=UTC)
    assert w.network == "ETH" and w.payment_reference == "WITHDRAWtest123" and w.status == "completed"
    assert failed.status == "failed" and failed.tx_hash is None


def test_deposit_and_withdraw_windows_are_inside_90_days():
    c, t = make(Router())
    since, until = datetime(2023, 1, 1, tzinfo=UTC), datetime(2023, 11, 1, tzinfo=UTC)   # 304 days
    list(c.fetch(Kind.DEPOSIT, since, until))
    list(c.fetch(Kind.WITHDRAWAL, since, until))
    for path in (bn.P_DEPOSITS, bn.P_WITHDRAWALS):
        calls = [qs(r) for r in t.requests if path_of(r) == path]
        assert len(calls) == 4
        assert all(int(q["endTime"]) - int(q["startTime"]) < 90 * 86400 * 1000 for q in calls)


def test_offset_pagination_for_deposits():
    def dep(i):
        return {"id": str(i), "amount": "1", "coin": "USDT", "network": "TRX", "status": 1, "txId": f"t{i}",
                "insertTime": 1698850000000 + i, "address": "a"}

    def h(req):
        q = qs(req)
        assert q["limit"] == "1000"
        off = int(q["offset"])
        return 200, [dep(i) for i in range(off, min(off + 1000, 1500))]

    c, t = make(Router(P_DEPOSITS=h))
    evs = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert len(evs) == 1500
    assert [qs(r)["offset"] for r in t.requests if path_of(r) == bn.P_DEPOSITS] == ["0", "1000"]


# ------------------------------------------------------------------------------ fiat
def test_fiat_deposit_and_withdrawal_normalisation():
    def h(req):
        q = qs(req)
        return 200, fx("fiat_deposit.json") if q["transactionType"] == "0" else fx("fiat_withdraw.json")

    c, t = make(Router(P_FIAT_ORDERS=h))
    dep = list(c.fetch(Kind.FIAT_DEPOSIT, SINCE, UNTIL))
    wd = list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))
    assert dep[0].kind is Kind.FIAT_DEPOSIT and dep[0].base_asset == "EUR"
    assert dep[0].base_qty == Decimal("99.50") and dep[0].fee_qty == Decimal("0.50") and dep[0].status == "completed"
    assert dep[0].payment_method == "BankAccount" and dep[0].external_id.startswith("7d76d611")
    assert wd[0].kind is Kind.FIAT_WITHDRAWAL and wd[0].status == "cancelled"
    assert {qs(r)["transactionType"] for r in t.requests if path_of(r) == bn.P_FIAT_ORDERS} == {"0", "1"}


# ------------------------------------------------------------------------------ convert
def test_convert_normalisation_price_and_status():
    c, _ = make(Router(P_CONVERT=fx("convert.json")))
    evs = list(c.fetch(Kind.CONVERT, SINCE, UNTIL))
    ok, bad = evs
    assert ok.kind is Kind.CONVERT and ok.status == "completed" and ok.external_id == "940708407462087200"
    assert (ok.base_asset, ok.quote_asset) == ("BNB", "USDT")        # acquired, given
    assert ok.base_qty == Decimal("0.06154036") and ok.quote_qty == Decimal("20")
    assert ok.price == Decimal("324.99") and ok.side is Side.BUY
    assert bad.status == "failed"


def test_convert_splits_window_when_more_data():
    calls = []

    def h(req):
        q = qs(req)
        span = int(q["endTime"]) - int(q["startTime"])
        calls.append(span)
        if span > 20 * 86400 * 1000:
            return 200, fx("convert_more.json")
        return 200, {"list": [], "moreData": False}

    c, _ = make(Router(P_CONVERT=h))
    list(c.fetch(Kind.CONVERT, SINCE, SINCE + timedelta(days=30)))
    assert len(calls) == 3 and calls[0] > calls[1]       # 30d -> 2 x 15d


# ------------------------------------------------------------------------------ whole-sync behaviour
def full_router():
    return Router(
        P_C2C=c2c_router, P_DEPOSITS=fx("deposits.json"), P_WITHDRAWALS=fx("withdrawals.json"),
        P_CONVERT=fx("convert.json"),
        P_FIAT_ORDERS=lambda r: (200, fx("fiat_deposit.json") if qs(r)["transactionType"] == "0" else fx("fiat_withdraw.json")),
        P_MY_TRADES=trades_router({0: fx("my_trades_bnbusdt_p1.json") + fx("my_trades_bnbusdt_p2.json")}),
    )


def test_sync_everything_is_get_only_whitelisted_and_never_writes():
    c, t = make(full_router())
    res = c.sync(SINCE, UNTIL)
    assert res.errors == {}
    kinds = {e.kind for e in res.events}
    assert kinds == {Kind.TRADE, Kind.P2P_ORDER, Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.FIAT_DEPOSIT,
                     Kind.FIAT_WITHDRAWAL, Kind.CONVERT}
    assert t.requests
    for r in t.requests:
        assert r.method == "GET" and r.body is None
        assert path_of(r) in bn._ALLOWED_PATHS
        low = r.full_url.lower()
        assert not any(x in low for x in ("order?", "/order/", "withdraw/apply", "transfer", "cancel", "getquote", "acceptquote"))
    assert res.events == sorted(res.events, key=lambda e: e.ts)


def test_sync_reuses_hint_kind_calls_for_symbol_discovery():
    c, t = make(full_router())
    c.sync(SINCE, UNTIL)
    # 19-day range -> exactly one window per endpoint; discovery must not call deposits etc. a second time
    for path in (bn.P_DEPOSITS, bn.P_WITHDRAWALS, bn.P_CONVERT):
        assert len([r for r in t.requests if path_of(r) == path]) == 1
    assert len([r for r in t.requests if path_of(r) == bn.P_C2C]) == 2           # BUY + SELL
    assert len([r for r in t.requests if path_of(r) == bn.P_FIAT_ORDERS]) == 2   # deposit + withdraw


def test_one_failing_kind_does_not_lose_the_others():
    r = full_router()
    r.routes[bn.P_FIAT_ORDERS] = lambda req: (400, {"code": -2015, "msg": "Invalid API-key, IP, or permissions for action."})
    c, _ = make(r)
    res = c.sync(SINCE, UNTIL)
    assert "fiat_deposit" in res.errors and "fiat_withdrawal" in res.errors
    assert any(e.kind is Kind.DEPOSIT for e in res.events)
    assert any(e.kind is Kind.TRADE for e in res.events)


def test_sync_deduplicates_and_keeps_raw_and_utc():
    c, _ = make(full_router())
    res = c.sync(SINCE, UNTIL)
    keys = [e.dedupe_key for e in res.events]
    assert len(keys) == len(set(keys))
    assert all(e.raw and e.ts.tzinfo is not None and e.ts.utcoffset() == timedelta(0) for e in res.events)
    assert all(isinstance(e.to_dict()["ts"], str) for e in res.events)


def test_weight_header_triggers_cooldown():
    slept = []

    class T:
        def send(self, req, timeout):
            return HttpResponse(200, {"X-MBX-USED-WEIGHT-1M": "5800"}, json.dumps(fx("time.json")))

    c = BinanceConnector(CREDS, http=HttpClient(T(), sleep=lambda s: None), clock=lambda: FIXED_NOW,
                         sleep=slept.append)
    c.ping()
    assert slept == [60]


# ------------------------------------------------------------------------------ guard rails / metadata
def test_non_whitelisted_path_is_refused():
    c, t = make(Router())
    with pytest.raises(SourceError):
        c._get("/api/v3/order", {"symbol": "BTCUSDT"})
    with pytest.raises(SourceError):
        c._get("/sapi/v1/capital/withdraw/apply")
    assert t.requests == []


def test_source_info_is_honest_and_complete():
    i = BinanceConnector.info
    assert i.slug == "binance" and i.status == "fixture_tested"
    assert i.docs_url.startswith("https://developers.binance.com/")
    assert i.required_permissions == ("Enable Reading",)
    assert i.p2p == "native"
    assert i.history_limits and i.region_notes
    assert {f.name for f in i.auth_fields if f.secret} == {"api_secret"}
    assert i.supports == frozenset({Kind.TRADE, Kind.P2P_ORDER, Kind.DEPOSIT, Kind.WITHDRAWAL,
                                    Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL, Kind.CONVERT})


def test_registry_discovers_binance():
    assert registry.discover(refresh=True)["binance"] is BinanceConnector
    assert bn.CONNECTOR is BinanceConnector
