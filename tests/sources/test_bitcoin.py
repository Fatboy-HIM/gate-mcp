"""Offline tests for the Bitcoin connector (mempool.space / Esplora format). Transaction JSON follows the
Esplora "Transaction format" (vin[].prevout, vout[].scriptpubkey_address, sats); the five transactions are
hand-built to exercise deposit, withdrawal with change, own-wallet move, 546-sat dust and paging."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from ceeledger_sources.connectors.bitcoin import CONNECTOR, BitcoinConnector, is_valid_btc_address
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import ApiError, RateLimitError, SourceError
from ceeledger_sources.core.http import HttpClient
from ceeledger_sources.core.models import Kind

from .conftest import FIXED_NOW, FakeTransport, load_fixture

ME = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
ME2 = "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy"
EXT1 = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
EXT2 = "bc1p0xlxvlhemja6c4dqv22uapctqupfhlxm9h8z3k2e72q4k9hcz7vqzk5jj0"
SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 2, 1, tzinfo=timezone.utc)
PAGE = 2                      # the real server returns 25; a tiny page forces the paging code to run


def make_handler(page=PAGE):
    data = load_fixture("bitcoin", "txs_all.json")
    txs = data["txs"]
    order = ["a6"] + data["order_newest_first"]            # a6 is unconfirmed: must be ignored

    def h(req):
        path = req.url.split("/api", 1)[1] if "/api" in req.url else req.url
        if path == "/blocks/tip/height":
            return 200, "905123"
        parts = path.strip("/").split("/")
        if parts[0] == "address" and len(parts) == 2:
            return 200, load_fixture("bitcoin", "address_info.json")
        assert parts[0] == "address" and parts[2:4] == ["txs", "chain"], path
        addr = parts[1]
        mine = [k for k in order if any(addr in (i["prevout"]["scriptpubkey_address"] for i in txs[k]["vin"])
                                        or addr in (o["scriptpubkey_address"] for o in txs[k]["vout"]) for _ in [0])]
        confirmed = [k for k in mine if txs[k]["status"]["confirmed"]]
        start = 0
        if len(parts) == 5:
            start = [txs[k]["txid"] for k in confirmed].index(parts[4]) + 1
        return 200, [txs[k] for k in confirmed[start:start + page]]

    return h


def make(h=None, **creds):
    t = FakeTransport(h or make_handler())
    c = BitcoinConnector({"address": ME, **creds}, http=HttpClient(t, sleep=lambda s: None, max_retries=0),
                         clock=lambda: FIXED_NOW)
    return c, t


def test_registry_and_info():
    assert CONNECTOR is BitcoinConnector and registry.get("bitcoin") is BitcoinConnector
    i = BitcoinConnector.info
    assert i.status == "fixture_tested" and i.category == "onchain" and i.slug == "bitcoin"
    assert [a.secret for a in i.auth_fields] == [False, False]
    assert BitcoinConnector.default_base_url == "https://mempool.space/api"


@pytest.mark.parametrize("addr,ok", [
    ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", True),
    ("3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy", True),
    ("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", True),
    ("BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KV8F3T4", True),
    ("bc1p0xlxvlhemja6c4dqv22uapctqupfhlxm9h8z3k2e72q4k9hcz7vqzk5jj0", True),
    ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb", False),                       # checksum
    ("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5", False),              # checksum
    ("tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx", False),              # testnet
    ("xpub6CUGRUonZSQ4TWtTMmzXdrXDtypWKiKrhko4egpiMZbpiaQL2jkwSB1icqYh2cfDfVxdx4df189oLKnC5fSwqPfgyP3hooxujYzAu3fDVmz", False),
    ("", False),
])
def test_address_validation(addr, ok):
    assert is_valid_btc_address(addr) is ok


def test_single_wallet_net_in_out():
    c, t = make()
    res = c.sync(SINCE, UNTIL)
    assert res.errors == {}
    ev = {e.tx_hash[:2]: e for e in res.events}
    # a1: +0.01 BTC from EXT1 (EXT1 also got change: irrelevant to us)
    d = ev["a1"]
    assert d.kind == Kind.DEPOSIT and d.base_qty == Decimal("0.01") and d.address == EXT1
    assert d.network == "BTC" and d.base_asset == "BTC" and d.external_id == "a1" * 32
    # a2: sent 0.004, 0.00599 returned as change, fee 1000 sats borne by us
    w = ev["a2"]
    assert w.kind == Kind.WITHDRAWAL and w.base_qty == Decimal("0.004") and w.address == EXT1
    assert w.fee_asset == "BTC" and w.fee_qty == Decimal("0.00001")
    # a3: second wallet ME2 is not supplied => ordinary withdrawal of the 500,000 sats (change excluded)
    assert ev["a3"].kind == Kind.WITHDRAWAL and ev["a3"].base_qty == Decimal("0.005") and ev["a3"].address == ME2
    # a4 = 546-sat dust attack, a6 = unconfirmed: both absent
    assert set(ev) == {"a1", "a2", "a3"}
    assert [e.ts for e in res.events] == sorted(e.ts for e in res.events)         # oldest first
    assert all(isinstance(e.base_qty, Decimal) for e in res.events)


def test_own_wallet_transfer_and_second_wallet_deposit():
    c, _ = make(address=f"{ME}, {ME2}")
    res = c.sync(SINCE, UNTIL)
    ev = {e.tx_hash[:2]: e for e in res.events}
    tr = ev["a3"]
    assert tr.kind == Kind.TRANSFER and tr.base_qty == Decimal("0.005")      # change back to ME not counted
    assert tr.address == ME2 and tr.account_id == ME and tr.fee_qty == Decimal("0.00001")
    assert ev["a5"].kind == Kind.DEPOSIT and ev["a5"].base_qty == Decimal("0.002")
    assert ev["a5"].account_id == ME2 and ev["a5"].address == EXT2
    assert len(res.events) == 4 and len({e.external_id for e in res.events}) == 4   # a3 seen twice, imported once


def test_paging_uses_last_seen_txid_and_stops_at_since():
    c, t = make()
    list(c.fetch(Kind.DEPOSIT, SINCE, UNTIL))
    urls = [r.url for r in t.requests]
    assert urls[0].endswith(f"/address/{ME}/txs/chain")
    assert urls[1].endswith(f"/address/{ME}/txs/chain/" + "a3" * 32)       # newest page [a4, a3] ended with a3
    assert all(r.method == "GET" and r.query == "" for r in t.requests)
    # window starting after a1 stops walking back once a page predates ``since``
    c, t = make()
    res = c.sync(datetime(2026, 1, 7, tzinfo=timezone.utc), UNTIL)
    assert {e.tx_hash[:2] for e in res.events} == {"a3"}
    assert len(t.requests) < 4


def test_dust_min_is_configurable():
    c, _ = make(dust_min="0.0000001")
    assert {e.tx_hash[:2] for e in c.sync(SINCE, UNTIL).events} == {"a1", "a2", "a3", "a4"}
    with pytest.raises(SourceError):
        make(dust_min="abc")[0].dust_min


def test_fee_only_when_all_inputs_are_ours_and_coinbase_deposit():
    h0 = make_handler()
    cj = {"txid": "c1" * 32, "fee": 3000, "status": {"confirmed": True, "block_time": 1768000000},
          "vin": [{"prevout": {"scriptpubkey_address": ME, "value": 100000}},
                  {"prevout": {"scriptpubkey_address": EXT1, "value": 100000}}],
          "vout": [{"scriptpubkey_address": EXT2, "value": 150000}, {"scriptpubkey_address": ME, "value": 47000}]}
    cb = {"txid": "c2" * 32, "fee": 0, "status": {"confirmed": True, "block_time": 1768100000},
          "vin": [{"is_coinbase": True, "prevout": None}], "vout": [{"scriptpubkey_address": ME, "value": 625000000}]}

    def h(req):
        if req.url.endswith("/txs/chain"):
            return 200, [cb, cj]
        return 200, []

    c, _ = make(h)
    ev = {e.tx_hash[:2]: e for e in c.sync(SINCE, UNTIL).events}
    assert ev["c1"].kind == Kind.WITHDRAWAL and ev["c1"].base_qty == Decimal("0.0015") and ev["c1"].fee_qty is None
    assert ev["c2"].kind == Kind.DEPOSIT and ev["c2"].address == "coinbase" and ev["c2"].base_qty == Decimal("6.25")


def test_missing_prevout_is_a_clear_error():
    bad = {"txid": "d1" * 32, "fee": 1, "status": {"confirmed": True, "block_time": 1768000000},
           "vin": [{"txid": "f" * 64}], "vout": [{"scriptpubkey_address": ME, "value": 5000}]}
    c, _ = make(lambda r: (200, [bad] if r.url.endswith("/txs/chain") else []))
    res = c.sync(SINCE, UNTIL)
    assert "prevout" in res.errors["deposit"]


def test_verify_ping_and_errors():
    c, t = make()
    v = c.verify()
    assert v.ok and v.risky_permissions == [] and "4 confirmed" in v.message and "bc1qw5" in v.account_label
    assert c.ping() == {"ok": True, "tip_height": 905123, "endpoint": "https://mempool.space/api"}
    assert not make(address="xpub6CUGRUonZSQ4TWtTMmzXdrXDtypWKiKrhko4egpiMZbpiaQL2jkwSB1icqYh2cfDfVxdx4df189oLKnC5fSwqPfgyP3hooxujYzAu3fDVmz")[0].verify().ok
    assert not make(address="")[0].verify().ok
    c, _ = make(lambda r: (404, "Invalid Bitcoin address"))
    assert not c.verify().ok
    with pytest.raises(RateLimitError):
        make(lambda r: (429, "rate limited"))[0].ping()


def test_alternative_base_url_blockstream():
    t = FakeTransport(make_handler())
    c = BitcoinConnector({"address": ME}, http=HttpClient(t, sleep=lambda s: None, max_retries=0),
                         base_url="https://blockstream.info/api/")
    c.verify()
    assert t.requests[0].url == f"https://blockstream.info/api/address/{ME}"


def test_live_shape_sample_from_mempool_space():
    """First tx of /address/1A1zP1...DivfNa/txs/chain captured from the real mempool.space API on 2026-12-07
    (a batch 'tribute' payout with taproot inputs/outputs). Real shape, so the Esplora docs match."""
    tx = load_fixture("bitcoin", "live_tx_sample.json")
    sender = "bc1pge0tgdp5c9wmjlq3ge694fne4jterr773u9amv0m4jum2cxa255s3r7k2j"
    since, until = datetime(2026, 12, 1, tzinfo=timezone.utc), datetime(2026, 12, 31, tzinfo=timezone.utc)

    def h(req):
        return 200, tx if req.url.endswith("/txs/chain") else []

    c, _ = make(h, address=EXT1)                                    # recipient wallet
    (ev,) = c.sync(since, until).events
    assert ev.kind == Kind.DEPOSIT and ev.base_qty == Decimal("0.00010454") and ev.address == sender
    c, _ = make(h, address=sender)                                  # payer wallet: spends 1 input, 10 foreign outputs
    (ev,) = c.sync(since, until).events
    assert ev.kind == Kind.WITHDRAWAL and ev.fee_qty == Decimal("0.00000502")
    assert ev.base_qty == Decimal("0.00378818")                     # 10 foreign outputs; 727,870-sat change excluded
