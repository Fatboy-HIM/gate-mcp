"""Offline tests for the EVM (Etherscan API V2) connector. Fixture shapes follow the example responses on
docs.etherscan.io (txlist / tokentx / getblocknobytime / common-error-messages); values are hand-built to
exercise decimals (USDT = 6 on Ethereum, 18 on BSC), spam, dust and own-wallet moves."""
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import evm
from ceeledger_sources.connectors.evm import CONNECTOR, EvmConnector, parse_chains
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError, SourceError
from ceeledger_sources.core.http import HttpClient
from ceeledger_sources.core.models import Kind

from .conftest import FIXED_NOW, FakeTransport, load_fixture

ME, ME2 = "0x" + "11" * 20, "0x" + "22" * 20
E1, E2 = "0x" + "33" * 20, "0x" + "44" * 20
SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 2, 1, tzinfo=timezone.utc)


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def fx(name):
    return load_fixture("evm", name)


def handler(req):
    p = q(req)
    chain, action, addr = p["chainid"], p["action"], p.get("address", "").lower()
    if action == "getblocknobytime":
        return 200, fx("blockno.json")
    table = {
        ("56", "txlist", ME): "txlist_bsc.json",
        ("56", "tokentx", ME): "tokentx_bsc.json",
        ("56", "tokentx", ME2): "tokentx_eme2.json",
        ("1", "txlist", ME): "txlist_eth.json",
        ("1", "tokentx", ME): "tokentx_eth.json",
    }
    return 200, fx(table.get((chain, action, addr), "empty.json"))


def make(h=handler, **creds):
    t = FakeTransport(h)
    c = EvmConnector({"address": ME, "api_key": "KEY", **creds},
                     http=HttpClient(t, sleep=lambda s: None, max_retries=0), clock=lambda: FIXED_NOW)
    c.min_interval = 0
    c._sleep = lambda s: None
    return c, t


def test_registry_and_info():
    assert CONNECTOR is EvmConnector and registry.get("evm") is EvmConnector
    f = {a.name: a for a in EvmConnector.info.auth_fields}
    assert f["address"].secret is False
    assert f["api_key"].secret is True          # docs mark apikey as required, so required=True here
    assert EvmConnector.info.status == "fixture_tested"
    assert "not BSC" in EvmConnector.info.history_limits


def test_parse_chains():
    assert list(parse_chains("")) == [1, 56]
    assert parse_chains("ethereum, bsc,137")[56] == ("BEP20", "BNB")
    assert parse_chains("43114:avax")[43114] == ("CHAIN43114", "AVAX")
    with pytest.raises(SourceError):
        parse_chains("43114")                    # unknown native symbol
    with pytest.raises(SourceError):
        parse_chains("solana")


def test_bsc_sync_decimals_dust_spam_and_fees():
    c, t = make(chains="56")
    res = c.sync(SINCE, UNTIL)
    assert res.errors == {}
    ev = {(e.kind, e.base_asset, e.tx_hash[2]): e for e in res.events}
    # native BNB
    d = ev[(Kind.DEPOSIT, "BNB", "a")]
    assert d.base_qty == Decimal("0.5") and d.network == "BEP20" and d.address == E1 and d.account_id == ME
    assert d.external_id == f"56:0x{'a' * 64}" and d.raw["chainid"] == 56
    w = ev[(Kind.WITHDRAWAL, "BNB", "b")]
    assert w.base_qty == Decimal("0.1") and w.fee_asset == "BNB"
    assert w.fee_qty == Decimal("0.000105")          # 21000 gas * 5 gwei
    # BEP20 USDT has 18 decimals
    u = ev[(Kind.DEPOSIT, "USDT", "1")]
    assert u.base_qty == Decimal("250.5") and u.network == "BEP20"
    assert u.external_id == f"56:0x{'1' * 64}:{'0x55d398326f99059ff775485246999027b3197955'}"
    # ME2 is not supplied, so this is an ordinary withdrawal
    assert ev[(Kind.WITHDRAWAL, "USDT", "3")].base_qty == Decimal("10")
    # dropped: zero-value contract call, failed tx, 1 wei dust, fake USDT contract, 1e-6 USDT dust
    assert len(res.events) == 4
    hashes = {e.tx_hash[2] for e in res.events}
    assert hashes.isdisjoint({"c", "d", "e", "2", "4"})


def test_ethereum_usdt_has_six_decimals_and_zero_dropped():
    c, _ = make(chains="1")
    res = c.sync(SINCE, UNTIL)
    usdt = [e for e in res.events if e.base_asset == "USDT"]
    assert len(usdt) == 1 and usdt[0].base_qty == Decimal("1234.56789") and usdt[0].network == "ERC20"
    eth = [e for e in res.events if e.base_asset == "ETH"]
    assert eth[0].base_qty == Decimal("2") and eth[0].kind == Kind.DEPOSIT


def test_default_chains_and_both_networks():
    c, t = make()
    res = c.sync(SINCE, UNTIL)
    assert {e.network for e in res.events} == {"ERC20", "BEP20"}
    assert {q(r)["chainid"] for r in t.requests} == {"1", "56"}


def test_own_wallet_transfer_between_two_addresses():
    c, _ = make(chains="56", address=f"{ME},{ME2.upper().replace('0X', '0x')}")
    res = c.sync(SINCE, UNTIL)
    tr = [e for e in res.events if e.kind == Kind.TRANSFER]
    assert len(tr) == 1                                   # present in both feeds, one event
    assert tr[0].base_qty == Decimal("10") and tr[0].account_id == ME and tr[0].address == ME2
    assert not [e for e in res.events if e.tx_hash[2] == "3" and e.kind != Kind.TRANSFER]


def test_request_shape_never_exposes_key_in_events():
    c, t = make(chains="56", api_key="SECRETKEY")
    res = c.sync(SINCE, UNTIL)
    first = [r for r in t.requests if q(r)["action"] == "getblocknobytime"][0]
    assert q(first)["closest"] == "after" and q(first)["timestamp"] == str(int(SINCE.timestamp()))
    tx = [q(r) for r in t.requests if q(r)["action"] == "txlist"][0]
    assert tx["startblock"] == "1000" and tx["sort"] == "asc" and tx["module"] == "account" and tx["chainid"] == "56"
    assert "SECRETKEY" not in repr(res.events) and "SECRETKEY" not in str([e.to_dict(True) for e in res.events])


def test_block_range_paging_with_boundary_block_and_overfull_block(monkeypatch):
    """5 transfers; block 11 holds 3 of them and page size is 2, so the connector must page inside a block."""
    monkeypatch.setattr(evm, "_PAGE", 2)
    rows = []
    for i, blk in enumerate([10, 11, 11, 11, 12]):
        rows.append({"blockNumber": str(blk), "timeStamp": str(1767700000 + i), "hash": "0x" + str(i) * 64,
                     "from": E1, "to": ME, "value": str(10 ** 18), "isError": "0", "txreceipt_status": "1",
                     "gasUsed": "21000", "gasPrice": "1", "confirmations": str(900 - i)})
    calls = []

    def h(req):
        p = q(req)
        if p["action"] == "getblocknobytime":
            return 200, {"status": "1", "message": "OK", "result": "10"}
        if p["action"] != "txlist":
            return 200, fx("empty.json")
        calls.append((p["startblock"], p["page"]))
        sel = [r for r in rows if int(r["blockNumber"]) >= int(p["startblock"])]
        off, page = int(p["offset"]), int(p["page"])
        out = sel[(page - 1) * off: page * off]
        # confirmations drift between calls: identity must ignore it
        out = [{**r, "confirmations": "1"} for r in out]
        return 200, ({"status": "1", "message": "OK", "result": out} if out else fx("empty.json"))

    c, _ = make(h, chains="1")
    got = list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert sorted(e.tx_hash for e in got) == sorted("0x" + str(i) * 64 for i in range(5))
    assert len({e.external_id for e in got}) == 5       # no duplicates from re-read boundary rows
    assert any(p == "2" for _, p in calls)              # paged within the over-full block
    assert max(int(s) for s, _ in calls) >= 11          # restarted from the last block seen, not page*offset


def test_identical_token_transfers_in_one_tx_get_counter_ids():
    row = load_fixture("evm", "tokentx_bsc.json")["result"][0]
    twin = dict(row)

    def h(req):
        p = q(req)
        if p["action"] == "tokentx":
            return 200, {"status": "1", "message": "OK", "result": [row, twin]}
        return 200, fx("blockno.json") if p["action"] == "getblocknobytime" else fx("empty.json")

    c, _ = make(h, chains="56")
    ids = sorted(e.external_id for e in c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    assert len(ids) == 2 and ids[1] == ids[0] + ":1"


def test_include_all_tokens_keeps_lookalike_separate():
    c, _ = make(chains="56", include_all_tokens="yes")
    res = c.sync(SINCE, UNTIL)
    fake = [e for e in res.events if e.tx_hash[2] == "2"]
    assert fake and fake[0].base_asset.startswith("USDT(0x666666") and fake[0].base_asset != "USDT"


def test_extra_tokens_and_dust_min():
    c, _ = make(chains="56", extra_tokens="56:0x" + "66" * 20)
    assert any(e.tx_hash[2] == "2" for e in c.sync(SINCE, UNTIL).events)
    c, _ = make(chains="56", dust_min="1000")
    assert not [e for e in c.sync(SINCE, UNTIL).events if e.kind == Kind.DEPOSIT]
    res = make(chains="56", extra_tokens="garbage")[0].sync(SINCE, UNTIL)
    assert "extra_tokens" in res.errors["deposit"] and res.events == []


def test_free_tier_chain_reported_but_other_chain_still_imported():
    def h(req):
        if q(req)["chainid"] == "56":
            return 200, fx("error_free_tier.json")
        return handler(req)

    c, _ = make(h)
    res = c.sync(SINCE, UNTIL)
    assert {e.network for e in res.events} == {"ERC20"}
    assert "paid Etherscan plan" in res.errors["deposit"] and "BEP20" in res.errors["deposit"]


def test_all_chains_failing_raises_and_invalid_key_is_auth_error():
    c, _ = make(lambda r: (200, fx("error_free_tier.json")), chains="56")
    res = c.sync(SINCE, UNTIL)
    assert res.events == [] and "paid Etherscan plan" in res.errors["deposit"]
    c, _ = make(lambda r: (200, fx("error_invalid_key.json")))
    res = c.sync(SINCE, UNTIL)
    assert "API key" in res.errors["deposit"]


def test_rate_limit_message_is_retried_then_succeeds():
    n = {"i": 0}
    sleeps = []

    def h(req):
        if q(req)["action"] == "txlist":
            n["i"] += 1
            return 200, fx("error_rate_limit.json") if n["i"] < 3 else fx("txlist_eth.json")
        return 200, fx("blockno.json") if q(req)["action"] == "getblocknobytime" else fx("empty.json")

    c, _ = make(h, chains="1")
    c._sleep = sleeps.append
    res = c.sync(SINCE, UNTIL)
    assert any(e.base_asset == "ETH" for e in res.events) and n["i"] == 3 and sleeps

    c, _ = make(lambda r: (200, fx("error_rate_limit.json")), chains="1")
    with pytest.raises(RateLimitError):
        c.ping()


def test_verify_paths():
    c, t = make(chains="1,56")
    v = c.verify()
    assert v.ok and v.risky_permissions == [] and "BEP20" in v.message
    # BSC on a free plan: ok overall, with a warning that explains why
    c, _ = make(lambda r: (200, fx("error_free_tier.json") if q(r)["chainid"] == "56" else fx("empty.json")))
    v = c.verify()
    assert v.ok and any("paid" in w for w in v.warnings)
    assert not make(address="0x123")[0].verify().ok
    assert not make(api_key="")[0].verify().ok
    c, _ = make(lambda r: (200, fx("error_invalid_key.json")))
    v = c.verify()
    assert not v.ok and "API key" in v.message
    assert not make(lambda r: (200, fx("error_free_tier.json")), chains="56")[0].verify().ok


def test_http_429_goes_through_http_client_and_missing_key_blocks_sync():
    c, _ = make(lambda r: (429, "slow down"), chains="1")
    with pytest.raises(RateLimitError):
        c.ping()
    c = EvmConnector({"address": ME}, http=HttpClient(FakeTransport(handler)))
    with pytest.raises(SourceError):
        c.sync(SINCE, UNTIL)


def test_apierror_on_unknown_failure():
    c, _ = make(lambda r: (200, {"status": "0", "message": "NOTOK", "result": "Error! Invalid address format"}),
                chains="1")
    with pytest.raises(ApiError):
        c.ping()


def test_live_keyless_answer_is_an_auth_error():
    """Real answer from api.etherscan.io when no apikey is sent (2026-12-07): the key is mandatory."""
    c, _ = make(lambda r: (200, fx("live_missing_key.json")), chains="1")
    with pytest.raises(AuthError):
        c.ping()
