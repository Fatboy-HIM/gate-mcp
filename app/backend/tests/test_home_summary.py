"""The Home screen's figures: money in and out, proof of funds, accounts, holdings and the tax estimate."""
from decimal import Decimal as D

from ledger import services
from ledger.models import Match, Membership, Resolution, Workspace

from .conftest import mk


def url(ws, q=""):
    return "/api/workspaces/%d/summary/%s" % (ws.pk, q)


def test_totals_months_and_proof_of_funds(ws, accounts, users, api, rates):
    opay = accounts["opay"]
    a = mk(ws, opay, "bank_in", "2026-11-02", fiat_amount=D("100000.00"))                 # linked to a sale
    b = mk(ws, opay, "bank_in", "2026-11-05", fiat_amount=D("50000.00"), label="Salary")  # categorised
    c = mk(ws, opay, "bank_in", "2026-12-01", fiat_amount=D("25000.00"))                  # noted in review
    mk(ws, opay, "bank_in", "2026-12-02", fiat_amount=D("25000.00"))                      # unexplained
    mk(ws, opay, "bank_out", "2026-12-03", fiat_amount=D("-40000.00"))
    sale = mk(ws, accounts["bin"], "p2p_sale", "2026-11-02", asset="USDT", units=D("55"), fiat_amount=D("100000.00"))
    Match.objects.create(workspace=ws, sale=sale, credit=a, by=users[0])
    Resolution.objects.create(workspace=ws, transaction=c, note="Refund from a friend", by=users[0])
    d = api(users[0]).get(url(ws, "?year=2026")).json()
    assert d["totals"] == {"money_in": "200000.00", "money_out": "40000.00", "net": "160000.00", "rows": 5}
    assert d["months"][10]["money_in"] == "150000.00" and d["months"][11]["money_out"] == "40000.00" and len(d["months"]) == 12
    p = d["proof"]
    assert p["explained_ngn"] == "175000.00" and p["unexplained_ngn"] == "25000.00" and p["percent"] == "87.5"
    assert p["by"] == {"linked_to_sale": "100000.00", "categorised": "50000.00", "noted_in_review": "25000.00"}
    bank = next(x for x in d["accounts"] if x["name"] == "Opay")
    assert bank["balance_ngn"] == "630000.00" and bank["state"] == "no_statement"


def test_tax_estimate_is_the_same_figure_as_the_gains_report(ws, accounts, users, api, rates):
    mk(ws, accounts["bin"], "buy", "2026-06-05", asset="BTC", units=D("1"), fiat_amount=D("1500000"))
    mk(ws, accounts["bin"], "sale", "2026-11-03", asset="BTC", units=D("0.5"), fiat_amount=D("3630000"))
    d = api(users[0]).get(url(ws, "?year=2026")).json()
    g = services.gains_report(ws)
    year = next(y for y in g["years"] if y["year"] == 2026)
    assert d["tax"]["status"] == "draft" and d["tax"]["estimate_ngn"] == year["tax_with_gain_ngn"]
    assert d["holdings"] == [{"asset": "BTC", "units": "0.5", "cost_usd": "500.00"}]


def test_company_gets_no_personal_tax_estimate(ws, users, api):
    Workspace.objects.filter(pk=ws.pk).update(taxpayer_type="company")
    assert api(users[0]).get(url(ws)).json()["tax"]["status"] == "company"


def test_strangers_get_404_and_bad_years_400(ws, users, api):
    assert api(users[2]).get(url(ws)).status_code == 404
    assert api(users[0]).get(url(ws, "?year=20x6")).status_code == 400
    assert api(users[1]).get(url(ws)).status_code == 200  # the accountant reads it too
    assert Membership.objects.filter(workspace=ws).count() == 2


def test_money_in_and_out_are_grouped_by_category_largest_first(ws, accounts, users, api, rates):
    opay = accounts["opay"]
    mk(ws, opay, "bank_in", "2026-03-02", fiat_amount=D("90000.00"), label="Salary")
    mk(ws, opay, "bank_in", "2026-04-02", fiat_amount=D("90000.00"), label="Salary")
    mk(ws, opay, "bank_in", "2026-04-09", fiat_amount=D("30000.00"))
    for i, (cat, amt) in enumerate([("Rent", 70000), ("Food", 9000), ("Fuel", 8000), ("Data", 7000), ("Gym", 6000), ("Books", 5000), ("Gifts", 4000)]):
        mk(ws, opay, "bank_out", "2026-05-%02d" % (i + 1), fiat_amount=-D(amt), label=cat)
    mk(ws, opay, "bank_out", "2026-06-01", fiat_amount=D("-3000.00"))
    d = api(users[0]).get(url(ws, "?year=2026")).json()
    assert d["money_in_by"] == [{"name": "Salary", "amount_ngn": "180000.00", "count": 2},
                                {"name": "Not explained yet", "amount_ngn": "30000.00", "count": 1}]
    out = d["money_out_by"]
    assert [r["name"] for r in out] == ["Rent", "Food", "Fuel", "Data", "Gym", "Everything else"]
    assert out[-1] == {"name": "Everything else", "amount_ngn": "12000.00", "count": 3}  # books, gifts and one with no category
