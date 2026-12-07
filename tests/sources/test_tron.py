"""Offline tests for the Tron connector. Fixture shapes follow the TronGrid OpenAPI examples
(developers.tron.network); ``trc20_all_tokens``/``trc20_usdt_*`` values are hand-built to exercise
decimals, dust, address poisoning and own-wallet moves."""
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs

import pytest

from ceeledger_sources.connectors import tron
from ceeledger_sources.connectors.tron import CONNECTOR, TronConnector, hex_to_tron, is_valid_tron_address, _scale
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, AuthError, RateLimitError
from ceeledger_sources.core.http import HttpClient
from ceeledger_sources.core.models import Kind

from .conftest import FIXED_NOW, FakeTransport, load_fixture

ME = "TBXSw8fM4jpQkGc6zZjsVABFpVN7UvXPdV"
ME2 = "TD5gsCwxykWsLN9aPrq2TAfNjByuZKYp4E"
EXT1 = "TEdvoHEatmDKvTh3o9vBRB9Vdtbhn4QFhy"
EXT2 = "TGCAjMXComunWZEXCT1LPBdcYbDVuyexBv"
USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 2, 1, tzinfo=timezone.utc)


def q(req):
    return {k: v[0] for k, v in parse_qs(req.query).items()}


def handler(req):
    p = q(req)
    addr = req.url.split("/accounts/")[1].split("/")[0]
    if req.url.endswith("/transactions/trc20"):
        if addr == ME:
            if p.get("contract_address") not in (None, USDT):
                return 200, load_fixture("tron", "trc20_empty.json")
            if p.get("contract_address") is None:
                return 200, load_fixture("tron", "trc20_all_tokens.json")
            return 200, load_fixture("tron", "trc20_usdt_page2.json" if p.get("fingerprint") else "trc20_usdt_page1.json")
        if addr == ME2:
            return 200, load_fixture("tron", "trc20_usdt_me2.json")
        return 200, load_fixture("tron", "trc20_empty.json")
    if req.url.endswith("/transactions"):
        return 200, load_fixture("tron", "trx_transactions.json" if addr == ME else "trc20_empty.json")
    raise AssertionError(req.url)


def make(h=handler, **creds):
    t = FakeTransport(h)
    http = HttpClient(t, sleep=lambda s: None, max_retries=0)
    return TronConnector({"address": ME, **creds}, http=http, clock=lambda: FIXED_NOW), t


def by_kind(res):
    out = {}
    for e in res.events:
        out.setdefault(e.kind, []).append(e)
    return out


def test_registry_and_info():
    assert CONNECTOR is TronConnector
    assert registry.get("tron") is TronConnector
    i = TronConnector.info
    assert i.status == "fixture_tested" and i.category == "onchain"
    f = {a.name: a for a in i.auth_fields}
    assert f["address"].secret is False and f["address"].required
    assert f["api_key"].secret is True and f["api_key"].required is False
    assert i.supports == {Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.TRANSFER}


def test_address_helpers():
    assert is_valid_tron_address(USDT) and is_valid_tron_address(ME)
    assert not is_valid_tron_address(USDT[:-1] + "k")          # checksum typo
    assert not is_valid_tron_address("0x" + "11" * 20)
    # vectors straight from the TronGrid docs example / the well-known USDT contract
    assert hex_to_tron("415cbdd86a2fa8dc4bddd8a8f69dba48572eec07fb") == "TJRabPrwbZy45sbavfcjinPJC18kjpRTv8"
    assert hex_to_tron("41a614f803b6fd780986a42c78ec9c7f77e6ded13c") == USDT


def test_decimal_scaling_is_exact():
    assert _scale("150250000", 6) == Decimal("150.25")
    # more digits than the default 28-digit Decimal context: must not be rounded
    big = _scale("123456789012345678901234567890", 18)
    assert format(big, "f") == "123456789012.345678901234567890"
    assert _scale("12154007", 6) == Decimal("12.154007")


def test_single_wallet_sync_classifies_and_filters():
    c, t = make()
    res = c.sync(SINCE, UNTIL)
    assert res.errors == {}
    ev = {(e.kind, e.base_asset, e.tx_hash[0]): e for e in res.events}
    # USDT deposit: 6 decimals
    d = ev[(Kind.DEPOSIT, "USDT", "a")]
    assert d.base_qty == Decimal("150.25") and isinstance(d.base_qty, Decimal)
    assert d.network == "TRC20" and d.address == EXT1 and d.account_id == ME
    assert d.external_id == "a" * 64 + ":" + USDT and d.ts == datetime(2026, 1, 5, tzinfo=timezone.utc)
    assert d.raw["transaction_id"] == "a" * 64
    # USDT withdrawal found on page 2 (fingerprint paging)
    w = ev[(Kind.WITHDRAWAL, "USDT", "d")]
    assert w.base_qty == Decimal("100") and w.address == EXT2
    # ME2 is not supplied here, so the 25 USDT move is an ordinary withdrawal
    assert ev[(Kind.WITHDRAWAL, "USDT", "e")].base_qty == Decimal("25")
    # TRX
    assert ev[(Kind.DEPOSIT, "TRX", "1")].base_qty == Decimal("12.154007")
    tw = ev[(Kind.WITHDRAWAL, "TRX", "3")]
    assert tw.base_qty == Decimal("5") and tw.fee_asset == "TRX" and tw.fee_qty == Decimal("0.268")
    # dropped: 1-unit dust, zero value, Approval, failed TRX tx, contract call, 1 sun TRX dust
    assert len(res.events) == 5
    assert all(e.tx_hash not in {"b" * 64, "c" * 64, "f" * 64, "2" * 64, "4" * 64, "5" * 64} for e in res.events)
    assert res.coverage["deposit"]["first"].startswith("2026-01-05")


def test_own_wallet_transfer_tagged_and_deduplicated():
    c, _ = make(address=f"{ME}, {ME2},{ME}")           # whitespace + duplicate tolerated
    res = c.sync(SINCE, UNTIL)
    k = by_kind(res)
    assert len(k[Kind.TRANSFER]) == 1                   # seen in both wallets' feeds, imported once
    tr = k[Kind.TRANSFER][0]
    assert tr.base_qty == Decimal("25") and tr.account_id == ME and tr.address == ME2
    assert tr.tx_hash == "e" * 64
    assert not any(e.tx_hash == "e" * 64 and e.kind != Kind.TRANSFER for e in res.events)
    assert len(k[Kind.DEPOSIT]) == 2 and len(k[Kind.WITHDRAWAL]) == 2


def test_paging_and_request_shape():
    c, t = make(api_key="KEY123")
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    trc = [r for r in t.requests if r.url.endswith("/transactions/trc20")]
    assert len(trc) == 2                                # page 1 + fingerprint page
    first, second = q(trc[0]), q(trc[1])
    assert second.pop("fingerprint") == "FP-PAGE-2"
    assert first == second                              # docs: all other params must stay identical
    assert first["contract_address"] == USDT and first["only_confirmed"] == "true"
    assert first["order_by"] == "block_timestamp,asc" and first["limit"] == "200"
    assert first["min_timestamp"] == str(int(SINCE.timestamp() * 1000))
    assert first["max_timestamp"] == str(int(UNTIL.timestamp() * 1000))
    assert all(r.headers["TRON-PRO-API-KEY"] == "KEY123" for r in t.requests)
    assert all(r.method == "GET" for r in t.requests)


def test_fetch_all_kinds_share_one_download():
    c, t = make()
    c.sync(SINCE, UNTIL)
    # 3 kinds, but each endpoint is hit once per page only
    assert len([r for r in t.requests if r.url.endswith("/transactions")]) == 1


def test_window_filter_excludes_outside_range():
    c, _ = make()
    res = c.sync(datetime(2026, 1, 7, tzinfo=timezone.utc), datetime(2026, 1, 9, tzinfo=timezone.utc))
    assert {e.tx_hash[0] for e in res.events} == {"3", "d"}        # 7 Jan TRX out, 8 Jan USDT out


def test_allow_list_blocks_fake_usdt_and_include_all_keeps_it_apart():
    c, _ = make()
    assert all(e.tx_hash != "9" * 64 for e in c.sync(SINCE, UNTIL).events)
    c, t = make(include_all_tokens="true")
    res = c.sync(SINCE, UNTIL)
    fake = [e for e in res.events if e.tx_hash == "9" * 64][0]
    assert fake.base_asset.startswith("USDT(") and fake.base_asset != "USDT"
    assert "contract_address" not in q([r for r in t.requests if r.url.endswith("/trc20")][0])


def test_dust_min_and_extra_tokens_config():
    c, _ = make(dust_min="200")
    res = c.sync(SINCE, UNTIL)
    assert not [e for e in res.events if e.kind == Kind.DEPOSIT]          # 150.25 and 12.15 < 200
    assert [e for e in res.events if e.kind == Kind.WITHDRAWAL]            # outgoing never dust-filtered
    c, t = make(extra_tokens="TFakeFakeFakeFakeFakeFakeFakeFakeFa")
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    scopes = {q(r).get("contract_address") for r in t.requests if r.url.endswith("/trc20")}
    assert scopes == {USDT, "TFakeFakeFakeFakeFakeFakeFakeFakeFa"}


def test_verify_ok_and_label():
    c, t = make()
    v = c.verify()
    assert v.ok and v.risky_permissions == [] and "TBXSw" in v.account_label
    assert any("API key" in w for w in v.warnings)
    assert len(t.requests) == 1 and q(t.requests[0])["limit"] == "1"


def test_verify_rejects_bad_checksum_without_network():
    c, t = make(address=USDT[:-1] + "k")
    v = c.verify()
    assert not v.ok and "valid Tron address" in v.message and t.requests == []
    assert not make(address="")[0].verify().ok


def test_verify_reports_rate_limit_and_403_hint():
    c, _ = make(lambda r: (429, load_fixture("tron", "error_rate_limited.json")))
    assert not c.verify().ok
    c, _ = make(lambda r: (403, "forbidden"))
    v = c.verify()
    assert not v.ok and "API key" in v.message
    with pytest.raises(RateLimitError):
        make(lambda r: (429, {}))[0].ping()


def test_api_error_body_is_surfaced():
    c, _ = make(lambda r: (400, load_fixture("tron", "error_bad_address.json")))
    with pytest.raises(ApiError) as e:
        c.ping()
    assert "valid account address" in str(e.value)


def test_missing_credentials_and_sync_collects_errors():
    c = TronConnector({}, http=HttpClient(FakeTransport(handler)))
    with pytest.raises(Exception):
        c.sync(SINCE, UNTIL)
    c, _ = make(lambda r: (400, load_fixture("tron", "error_bad_address.json")))
    res = c.sync(SINCE, UNTIL)
    assert set(res.errors) == {"deposit", "withdrawal", "transfer"} and res.events == []


def test_live_shape_sample_from_trongrid_mainnet():
    """Response captured from the real TronGrid mainnet API (2026-12-07, via a public fetch; the sandbox
    itself cannot reach the host). It matches the docs shape that the other fixtures follow."""
    live = load_fixture("tron", "live_trc20_usdt_contract.json")
    c, _ = make(lambda r: (200, live if r.url.endswith("/trc20") else load_fixture("tron", "trc20_empty.json")),
                address=USDT)
    res = c.sync(datetime(2019, 1, 1, tzinfo=timezone.utc), datetime(2020, 1, 1, tzinfo=timezone.utc))
    got = sorted((e.base_qty, e.kind) for e in res.events)
    assert got == [(Decimal("1.5"), Kind.DEPOSIT), (Decimal("10.200971"), Kind.DEPOSIT)]
