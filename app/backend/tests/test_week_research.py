"""The ideas built on 28 Dec 2026, each tested against the rule it rests on.

Sources read on 28 Dec 2026:
  * NRS Information Circular 2026/21 (31 July 2026): 1% WHT, 1.5% stamp duty and 7.5% VAT on fees (paras 6.2, 6.3, 8.0, 8.1); gifts
    (7.1 item 15); NFT minting not income (7.2.4); creator sales are business income (9.5(5), table 7.1 items 12, 13); connected-person
    losses at market value (9.4(9)); the WHT credit (9.1.2 step 5, 9.4(4)).
  * Nigeria Tax Act 2025: s.36(2) (receiver's cost of a gift), s.54 (no gain on a gift), Thirteenth Schedule (VAT suspended),
    s.156(4)-(5) (input VAT).
  * Deduction of Tax at Source (Withholding) Regulations 2024, reg. 8 and the Third Schedule (credit with a receipt).
  * Nigeria Tax Administration Act 2025: s.3(2)(a) and First Schedule (state of residence on 1 January), s.13, s.101.
"""
from datetime import date
from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from ledger import yearend
from ledger.models import NafemRate, WhtReceipt
from taxengine import (
    Disposal, RateTable, compute, disposal_wht, expected_disposal_wht, input_vat_recoverable, invoice_totals, net_by_year, rate_on,
    receipt_gaps, received_with_fmv,
)
from taxengine.invoicing import Line, SUSPENDED
from .conftest import mk


def url(ws, path):
    return "/api/workspaces/%d/%s" % (ws.pk, path)


def gains(api, users, ws):
    return api(users[0]).get(url(ws, "gains/")).json()


def year(data, y):
    return next(r for r in data["years"] if r["year"] == y)


@pytest.fixture
def late_rates(db):
    for on, r in [("2026-08-03", "1500"), ("2026-09-01", "1600"), ("2026-10-01", "1500")]:
        NafemRate.objects.create(on=date.fromisoformat(on), naira_per_usd=D(r), source="test table")


# ── dated rates ──
def test_rates_start_on_the_circular_date_and_a_later_row_takes_over():
    assert rate_on("wht_disposal", date(2026, 7, 30)) is None
    assert rate_on("wht_disposal", date(2026, 7, 31)).rate == D("0.01")
    assert rate_on("stamp_duty", date(2026, 12, 1)).rate == D("0.015")
    assert rate_on("vat_fee", date(2026, 12, 1)).rate == D("0.075")
    from taxengine.withholding import DatedRate
    sched = (DatedRate("wht_disposal", D("0.01"), date(2026, 7, 31), "a"), DatedRate("wht_disposal", D("0.005"), date(2027, 1, 1), "b"))
    assert rate_on("wht_disposal", date(2026, 12, 31), sched).rate == D("0.01")
    assert rate_on("wht_disposal", date(2027, 1, 2), sched).rate == D("0.005")


def test_wht_expected_from_the_circular_date(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="BTC", units=D("0.01"), fiat_amount=D("1500000"))
    mk(ws, accounts["bin"], "sale", "2026-09-01", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"))
    y = year(gains(api, users, ws), 2026)
    assert y["expected_wht_ngn"] == "19700.00"  # 1% of 1,970,000
    assert y["claimable_wht_ngn"] == "0.00" and y["wht_missing_proof"] == 1


# ── WHT receipts ──
def test_receipt_gaps_follow_the_third_schedule():
    full = {"receipt_number": "R1", "receipt_date": date(2026, 9, 2), "payer_name": "Quidax", "payer_tin": "123", "amount_ngn": D("19700")}
    assert receipt_gaps(full) == []
    assert receipt_gaps(full | {"payer_tin": ""}) == ["payer_tin"]
    assert receipt_gaps(full | {"amount_ngn": D("0")}) == ["amount_ngn"]


def test_only_receipted_withholding_is_credited(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="BTC", units=D("0.02"), fiat_amount=D("3000000"))
    s1 = mk(ws, accounts["bin"], "sale", "2026-09-01", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"))
    mk(ws, accounts["bin"], "sale", "2026-10-01", asset="BTC", units=D("0.01"), fiat_amount=D("1600000"))
    before = year(gains(api, users, ws), 2026)
    assert D(before["expected_wht_ngn"]) == D("35700.00")
    assert D(before["balance_ngn"]) == D(before["extra_tax_ngn"])  # no receipt, no credit
    body = {"receipt_number": "QDX-0912", "receipt_date": "2026-09-02", "payer_name": "Quidax Technologies Limited",
            "payer_tin": "12345678-0001", "amount_ngn": "19700.00", "period": "Sep 2026"}
    assert api(users[1]).post(url(ws, "wht/%d/receipt/" % s1.pk), body, format="json").status_code == 403  # accountant
    r = api(users[0]).post(url(ws, "wht/%d/receipt/" % s1.pk), body, format="json")
    assert r.status_code == 201, r.content
    after = year(gains(api, users, ws), 2026)
    assert after["claimable_wht_ngn"] == "19700.00" and after["wht_missing_proof"] == 1
    assert D(after["balance_ngn"]) == D(after["extra_tax_ngn"]) - D("19700.00")
    assert after["wht_check"]["state"] == "platform_withheld_less"
    check = api(users[1]).get(url(ws, "wht/")).json()
    assert len(check["rows"]) == 2 and sum(1 for x in check["rows"] if x["wht_receipt"]) == 1
    items = api(users[0]).get(url(ws, "review/")).json()
    assert [i for i in items["items"] if i["type"] == "wht"] if isinstance(items, dict) else [i for i in items if i["type"] == "wht"]
    assert api(users[0]).delete(url(ws, "wht/%d/receipt/" % s1.pk)).status_code == 204
    assert not WhtReceipt.objects.exists()


def test_receipt_refused_when_incomplete_or_off_platform(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="BTC", units=D("0.02"), fiat_amount=D("3000000"))
    s = mk(ws, accounts["bin"], "sale", "2026-09-01", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"))
    p = mk(ws, accounts["bin"], "p2p_sale", "2026-09-01", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"), off_platform=True)
    r = api(users[0]).post(url(ws, "wht/%d/receipt/" % s.pk), {"receipt_number": "R", "receipt_date": "2026-09-02", "payer_name": "Q",
                                                                "payer_tin": "", "amount_ngn": "19700"}, format="json")
    assert r.status_code == 400 and "payer tin" in r.json()["error"]
    r = api(users[0]).post(url(ws, "wht/%d/receipt/" % p.pk), {"receipt_number": "R", "receipt_date": "2026-09-02", "payer_name": "Q",
                                                                "payer_tin": "1", "amount_ngn": "19700"}, format="json")
    assert r.status_code == 400


# ── gifts ──
def test_a_gift_given_is_not_a_gain_and_removes_the_units():
    rates = RateTable({date(2026, 9, 1): "1600"})
    acqs = [received_with_fmv("b", "BTC", date(2026, 8, 3), "1", "1000")]
    out = compute(acqs, [Disposal("g", "BTC", date(2026, 9, 1), "1", proceeds_usd="0", gift=True)], rates)
    d = out.disposals[0]
    assert d.gift and d.gain_ngn == 0 and d.cost_usd == D("1000") and d.complete
    assert net_by_year(out.disposals) == {}  # a gift is not netted
    assert out.lots[0].remaining == 0


def test_a_gift_needs_no_rate():
    out = compute([received_with_fmv("b", "BTC", date(2026, 8, 3), "1", "1000")],
                  [Disposal("g", "BTC", date(2026, 12, 25), "1", proceeds_usd="0", gift=True)], RateTable({}))
    assert out.disposals[0].gain_ngn == 0


def test_gift_received_carries_the_givers_cost_and_is_not_income(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "gift_in", "2026-08-03", asset="ETH", units=D("1"), usd_amount=D("2000"))
    mk(ws, accounts["bin"], "sale", "2026-09-01", asset="ETH", units=D("1"), fiat_amount=D("4000000"))
    g = gains(api, users, ws)
    assert g["disposals"][0]["gain_ngn"] == "800000.00"  # 4,000,000 / 1,600 = $2,500; less $2,000 cost = $500 x 1,600
    assert year(g, 2026)["reward_income_ngn"] == "0"  # nothing taxed on receipt
    assert g["gifts"][0]["kind"] == "gift_in"


def test_gift_received_without_a_cost_blocks(ws, accounts, late_rates, users, api):
    t = mk(ws, accounts["bin"], "gift_in", "2026-08-03", asset="ETH", units=D("1"))
    g = gains(api, users, ws)
    assert g["blocked"] and g["problems"][0]["tx"] == t.pk


def test_gift_given_through_the_api(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="BTC", units=D("0.01"), fiat_amount=D("1500000"))
    mk(ws, accounts["bin"], "gift_out", "2026-09-01", asset="BTC", units=D("0.01"))
    g = gains(api, users, ws)
    assert g["blocked"] is False and g["years"] == [] and g["disposals"][0]["gift"] is True


# ── connected persons ──
def test_connected_person_loss_uses_market_value_but_a_gain_keeps_the_price():
    rates = RateTable({date(2026, 9, 1): "1000"})
    acq = [received_with_fmv("b", "BTC", date(2026, 8, 3), "2", "2000")]
    loss = compute(acq, [Disposal("s", "BTC", date(2026, 9, 1), "1", proceeds_ngn="500000", market_usd="1200")], rates).disposals[0]
    assert loss.valued_at_market and loss.gain_usd == D("200")  # $1,200 market - $1,000 cost, not $500 - $1,000
    gain = compute(acq, [Disposal("s", "BTC", date(2026, 9, 1), "1", proceeds_ngn="1500000", market_usd="1200")], rates).disposals[0]
    assert not gain.valued_at_market and gain.gain_usd == D("500")


def test_connected_person_needs_market_value(ws, accounts, users, api):
    r = api(users[0]).post(url(ws, "transactions/"), {"account": accounts["bin"].pk, "occurred_on": "2026-09-01", "kind": "sale",
                                                      "asset": "BTC", "units": "1", "fiat_amount": "100", "connected_person": True}, format="json")
    assert r.status_code == 400


# ── NFTs ──
def test_creator_nft_sale_is_business_income_with_no_wht(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="ART1", units=D("1"), usd_amount=D("0.01"), category=5)
    mk(ws, accounts["bin"], "sale", "2026-09-01", asset="ART1", units=D("1"), fiat_amount=D("1600000"), category=5, nft_role="creator")
    g = gains(api, users, ws)
    y = year(g, 2026)
    assert D(y["nft_business_income_ngn"]) == D("1599984.00")  # $1,000 - $0.01 cost, at 1,600
    assert D(y["taxable_gain_ngn"]) == 0 and D(y["expected_wht_ngn"]) == 0
    assert g["disposals"][0]["business_income"] is True
    assert any("business income" in w for w in g["warnings"])


def test_investor_nft_resale_is_a_gain_with_wht(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="ART1", units=D("1"), fiat_amount=D("1500000"), category=5, nft_role="investor")
    mk(ws, accounts["bin"], "sale", "2026-09-01", asset="ART1", units=D("1"), fiat_amount=D("3200000"), category=5, nft_role="investor")
    y = year(gains(api, users, ws), 2026)
    assert y["taxable_gain_ngn"] == "1600000.00" and y["expected_wht_ngn"] == "32000.00"


def test_nft_role_only_on_category_5(ws, accounts, users, api):
    r = api(users[0]).post(url(ws, "transactions/"), {"account": accounts["bin"].pk, "occurred_on": "2026-09-01", "kind": "buy",
                                                      "asset": "BTC", "units": "1", "fiat_amount": "100", "nft_role": "creator"}, format="json")
    assert r.status_code == 400


# ── VAT inside fees ──
def test_fee_vat_is_only_what_a_statement_shows_and_never_above_the_fee(ws, accounts, late_rates, users, api):
    base = {"account": accounts["bin"].pk, "occurred_on": "2026-08-03", "kind": "buy", "asset": "BTC", "units": "0.01", "fiat_amount": "1500000"}
    assert api(users[0]).post(url(ws, "transactions/"), base | {"fee_usd": "2.00", "fee_vat_usd": "3.00"}, format="json").status_code == 400
    assert api(users[0]).post(url(ws, "transactions/"), base | {"fee_usd": "2.15", "fee_vat_usd": "0.15"}, format="json").status_code == 201
    assert api(users[0]).post(url(ws, "transactions/"), base | {"fee_usd": "1.00", "source_ref": "b"}, format="json").status_code == 201
    fees = gains(api, users, ws)["fees"][0]
    assert fees["fees_usd"] == "3.15" and fees["vat_usd"] == "0.15" and fees["fees_without_vat_figure"] == 1


# ── VAT suspended ──
def test_suspended_supplies_carry_no_vat_and_input_vat_is_left_to_an_accountant():
    t = invoice_totals([Line("1", "1000", "standard"), Line("1", "500", SUSPENDED)])
    assert t.vat_total == D("75.00") and t.vat_by_category[SUSPENDED] == (D("500.00"), D("0.00"))
    assert input_vat_recoverable("zero_rated") is True and input_vat_recoverable("exempt") is False
    assert input_vat_recoverable("suspended") is None


# ── state, SEC status, e-invoicing dates ──
def test_state_of_residence_names_the_tax_office(ws, users, api):
    r = api(users[0]).patch(url(ws, ""), {"residence_state": "LA"}, format="json").json()
    assert r["tax_office"]["office"].startswith("Lagos State Internal Revenue Service") and r["tax_office"]["confirmed"]
    assert api(users[0]).patch(url(ws, ""), {"residence_state": "XX"}, format="json").status_code == 400
    r = api(users[0]).patch(url(ws, ""), {"residence_state": "KN"}, format="json").json()
    assert r["tax_office"]["confirmed"] is False  # named from a secondary list: the screen says to check with the state


def test_turnover_band_sets_the_einvoicing_dates(ws, users, api):
    r = api(users[0]).patch(url(ws, ""), {"turnover_band": "emerging"}, format="json").json()
    assert r["einvoicing_timing"]["go_live"] == "2027-07-01" and r["einvoicing_timing"]["secondary"] is True
    r = api(users[0]).patch(url(ws, ""), {"turnover_band": "medium"}, format="json").json()
    assert r["einvoicing_timing"]["go_live"] == "2026-07-01" and "2027" in r["einvoicing_timing"]["enforcement"]


def test_exchange_accounts_carry_their_sec_status(ws, accounts, users, api):
    a = accounts["bin"]
    r = api(users[0]).patch(url(ws, "accounts/%d/" % a.pk), {"platform": "binance"}, format="json").json()
    assert r["platform_status"]["status"] == "not_registered"
    r = api(users[0]).post(url(ws, "accounts/"), {"name": "Quidax", "kind": "exchange", "platform": "quidax"}, format="json").json()
    assert r["platform_status"]["status"] == "registered"
    assert api(users[0]).patch(url(ws, "accounts/%d/" % accounts["gtb"].pk), {"platform": "luno"}, format="json").status_code == 400
    ref = api(users[0]).get("/api/reference/").json()
    assert len(ref["states"]) == 37 and any(p["key"] == "luno" for p in ref["platforms"])


# ── the filing checklist ──
def test_filing_checklist_lists_what_is_left(ws, accounts, late_rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-08-03", asset="BTC", units=D("0.01"), fiat_amount=D("1500000"))
    mk(ws, accounts["bin"], "sale", "2026-09-01", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"))
    mk(ws, accounts["bin"], "swap", "2026-11-11", asset="ETH", units=D("1"), usd_amount=D("1"), counter_asset="SOL", counter_units=D("1"))
    c = api(users[1]).get(url(ws, "filing-checklist/?year=2026")).json()
    assert c["deadline"] == "2027-03-31" and "sets no day" in c["deadline_note"]
    items = {i["key"]: i for i in c["items"]}
    assert not items["tax_id"]["done"] and not items["state"]["done"]
    assert not items["rates"]["done"] and items["rates"]["count"] == 1
    assert not c["ready"]


def test_filing_deadline_counts_down():
    assert yearend.filing_deadline(2026) == date(2027, 3, 31)


# ── data protection evidence ──
def test_ndpa_evidence_is_staff_only_and_counts_not_lists(ws, users, api):
    assert api(users[0]).get("/api/staff/ndpa-evidence/").status_code == 403
    users[2].is_staff = True
    users[2].save()
    r = api(users[2]).get("/api/staff/ndpa-evidence/?from=2026-01-01&to=2026-12-31")
    assert r.status_code == 200
    body = r.json()
    assert {"records_of_processing", "consent", "data_subject_requests", "deletions", "breaches", "access"} <= set(body)
    assert all(row["country"] == "not set" for row in body["records_of_processing"]["locations"] if row["what"].startswith("Main"))
    assert "jessie" not in r.content.decode()  # people are counted, not named (staff usernames aside)


# ── CBN rate files ──
NFEM_CSV = ("Date,NFEM Rate (N/US$),Highest Rate,Lowest Rate,Closing Rate,Simple Aver. Rate (Mean),NFEM Interbank Turnover (US$)\n"
            "01/12/2026,1452.3400,1460,1440,1455,1451.2,1000\n"
            "02/12/2026,\"1,453.10\",1461,1441,1456,1452.2,1000\n"
            "04/12/2026,1450.00,1460,1440,1455,1451.2,1000\n")
OLD_CSV = ("Date,Currency,Buying(NGN),Central(NGN),Selling(NGN)\n"
           "2026-12-01,US DOLLAR,1451,1452.34,1453\n2026-12-01,POUNDS STERLING,1900,1901,1902\n")


def test_parse_nfem_export_and_find_missing_weekdays():
    rows, layout = yearend.parse_cbn_rates(NFEM_CSV.encode(), "rates.csv")
    assert layout.startswith("NFEM") and [r["naira_per_usd"] for r in rows] == [D("1452.3400"), D("1453.10"), D("1450.00")]
    assert rows[0]["on"] == date(2026, 12, 1)
    assert yearend.missing_weekdays([r["on"] for r in rows]) == [date(2026, 12, 3)]


def test_parse_older_export_takes_central_usd_only():
    rows, layout = yearend.parse_cbn_rates(OLD_CSV.encode(), "old.csv")
    assert "Central" in layout and len(rows) == 1 and rows[0]["naira_per_usd"] == D("1452.34")


def test_unknown_layout_is_refused():
    with pytest.raises(yearend.RateFileError):
        yearend.parse_cbn_rates(b"a,b\n1,2\n", "x.csv")


def test_rate_file_upload_previews_then_saves(users, api, db):
    u = users[0]
    u.is_staff = True
    u.save()
    f = lambda: SimpleUploadedFile("rates.csv", NFEM_CSV.encode(), content_type="text/csv")
    r = api(u).post("/api/rates/file/", {"file": f(), "preview": "true"}, format="multipart").json()
    assert r["saved"] is False and r["rows"] == 3 and r["missing_weekdays"] == ["2026-12-03"]
    assert NafemRate.objects.count() == 0
    r = api(u).post("/api/rates/file/", {"file": f()}, format="multipart").json()
    assert r["saved"] is True and NafemRate.objects.count() == 3
    assert NafemRate.objects.get(on=date(2026, 12, 2)).source == "CBN NFEM page, NFEM rate"
    assert api(users[1]).post("/api/rates/file/", {"file": f()}, format="multipart").status_code == 403


def test_disposal_wht_helper_skips_stablecoins():
    class R:
        def __init__(self, cat):
            self.category, self.on, self.gross_ngn = cat, date(2026, 9, 1), D("100000")
    assert disposal_wht(R(1)) == D("1000.00") and disposal_wht(R(2)) == D("0.00")
    assert expected_disposal_wht([R(1), R(2), R(5)]) == D("2000.00")
