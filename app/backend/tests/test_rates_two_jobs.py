"""Two rates, each for its own job: the official CBN (NFEM) rate values every tax figure, and the rate the person's own record
shows is kept, shown and compared. Decided with the owner on 20 Dec 2026 after checking NRS Circular 2026/21 and NTA 2025 s.20(4)."""
from datetime import date
from decimal import Decimal as D

from ledger import services
from ledger.models import NafemRate, SignOff
from .conftest import mk


def url(ws, path):
    return "/api/workspaces/%d/%s" % (ws.pk, path)


def test_own_rate_never_changes_a_tax_figure(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("600000"))
    sale = mk(ws, accounts["bin"], "sale", "2026-11-08", asset="BTC", units=D("0.01"), fiat_amount=D("1001000"))
    before = api(users[0]).get(url(ws, "gains/")).json()
    sale.own_rate = D("1900.0000")
    sale.save()
    after = api(users[0]).get(url(ws, "gains/")).json()
    for k in ("gain_ngn", "gain_usd", "proceeds_usd", "rate"):
        assert before["disposals"][0][k] == after["disposals"][0][k]
    assert before["years"] == after["years"]
    d = after["disposals"][0]
    assert d["rate"] == "1820.0000" and d["rate_source"] == "test table"
    assert d["own_rate"] == "1900.0000" and d["own_rate_source"] == "record"
    # 1,001,000 naira at the person's 1,900 is $526.84...; at the official 1,820 that is 958,852.63 naira, so the gap is 42,147.37
    assert d["rate_gap_ngn"] == "42147.37"
    assert after["rate_gap_total_ngn"] == "42147.37"


def test_stablecoin_price_is_shown_as_the_trade_rate(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-11-01", asset="USDT", units=D("100"), fiat_amount=D("181200"))
    mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="USDT", units=D("100"), fiat_amount=D("187000"), category=2)
    d = api(users[0]).get(url(ws, "gains/")).json()["disposals"][0]
    assert d["own_rate"] == "1870" or D(d["own_rate"]) == D("1870")
    assert d["own_rate_source"] == "stablecoin"
    assert D(d["rate_gap_ngn"]) == D("5000.00")  # 187,000 received; 100 dollars at the official 1,820 is 182,000


def test_no_own_rate_means_no_gap(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("600000"))
    mk(ws, accounts["bin"], "sale", "2026-11-08", asset="BTC", units=D("0.01"), fiat_amount=D("1001000"))
    d = api(users[0]).get(url(ws, "gains/")).json()["disposals"][0]
    assert d["own_rate"] is None and d["own_rate_source"] is None and d["rate_gap_ngn"] is None


def test_owner_can_record_the_rate_on_their_record(ws, accounts, users, api):
    body = {"account": accounts["gtb"].pk, "occurred_on": "2026-11-08", "kind": "bank_in", "fiat_amount": "155000.00",
            "description": "Client paid $100, converted by the bank", "own_rate": "1550"}
    r = api(users[0]).post(url(ws, "transactions/"), body, format="json")
    assert r.status_code == 201 and D(r.json()["own_rate"]) == D("1550")
    bad = dict(body, own_rate="0", description="zero")
    assert api(users[0]).post(url(ws, "transactions/"), bad, format="json").status_code == 400


def test_rates_page_lists_needed_days_official_and_own(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("600000"))
    mk(ws, accounts["bin"], "sale", "2026-11-09", asset="BTC", units=D("0.01"), fiat_amount=D("1001000"), own_rate=D("1900"))
    mk(ws, accounts["gtb"], "bank_in", "2026-11-03", fiat_amount=D("155000"), own_rate=D("1550"), description="Client payment")
    data = api(users[1]).get(url(ws, "rates/")).json()  # the accountant can read it too
    by_day = {r["on"]: r for r in data["rows"]}
    assert by_day["2026-11-09"]["official"] is None and data["missing"] == 1  # no rate on the 9th and look-back is off
    assert by_day["2026-06-05"]["official"]["rate"] == "1500.0000"
    nov3 = by_day["2026-11-03"]
    assert nov3["needed"] is False and nov3["own"][0]["rate"] == "1550.00" and nov3["own"][0]["gap_per_usd"] == "-265.00"
    assert data["table"]["count"] == 5 and data["table"]["latest"]["on"] == "2026-11-08"


def test_rates_page_is_members_only(ws, users, api):
    assert api(users[2]).get(url(ws, "rates/")).status_code == 404


def test_fingerprint_unchanged_until_an_own_rate_is_set(ws, accounts, rates, users):
    t = mk(ws, accounts["gtb"], "bank_in", "2026-11-03", fiat_amount=D("155000"))
    fp = services.current_fingerprint(ws)
    t.own_rate = D("1550")
    t.save()
    assert services.current_fingerprint(ws) != fp
