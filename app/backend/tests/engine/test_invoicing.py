from datetime import date
from decimal import Decimal as D

import pytest

from taxengine import InvoiceError, Line, build_irn, invoice_totals, parse_irn
from taxengine.invoicing import EXEMPT, STANDARD, ZERO_RATED


def test_circular_2026_05_illustration_6_output_vat():
    # AG Motors: sales of N200,000,000 at 7.5% give output VAT of N15,000,000.
    t = invoice_totals([Line("1", "200000000")])
    assert t.vat_total == D("15000000.00")
    assert t.payable == D("215000000.00")


def test_vat_is_worked_out_per_category_not_per_line():
    # Three N1 lines: VAT per line would be 0.08 x 3 = 0.24; on the total it is 3.00 x 7.5% = 0.225 -> 0.23.
    t = invoice_totals([Line("1", "1.00"), Line("1", "1.00"), Line("1", "1.00")])
    assert t.net_total == D("3.00")
    assert t.vat_total == D("0.23")


def test_zero_rated_and_exempt_lines_carry_no_vat_but_are_kept_apart():
    t = invoice_totals([
        Line("2", "5000", STANDARD),
        Line("10", "300", ZERO_RATED),
        Line("1", "4000", EXEMPT, discount="500"),
    ])
    assert t.net_total == D("16500.00")
    assert t.vat_by_category == {STANDARD: (D("10000.00"), D("750.00")), ZERO_RATED: (D("3000.00"), D("0.00")), EXEMPT: (D("3500.00"), D("0.00"))}
    assert t.vat_total == D("750.00")
    assert t.payable == D("17250.00")


def test_fractional_quantities_round_once_to_the_kobo():
    t = invoice_totals([Line("2.5", "333.333")])  # 833.3325 -> 833.33
    assert t.lines[0].net == D("833.33")
    assert t.vat_total == D("62.50")  # 833.33 x 0.075 = 62.49975 -> 62.50


@pytest.mark.parametrize("line", [
    Line("0", "100"), Line("-1", "100"), Line("1", "-5"), Line("1", "100", discount="-1"),
    Line("1", "100", discount="101"), Line("1", "100", vat_category="reduced"),
])
def test_bad_lines_are_refused(line):
    with pytest.raises(InvoiceError):
        invoice_totals([line])


def test_floats_and_empty_invoices_are_refused():
    with pytest.raises(TypeError):
        invoice_totals([Line(1.5, "100")])
    with pytest.raises(InvoiceError):
        invoice_totals([])


def test_irn_matches_the_nrs_example_and_round_trips():
    irn = build_irn("INV001", "94nd90nr", date(2024, 6, 11))
    assert irn == "INV001-94ND90NR-20240611"
    assert parse_irn(irn) == ("INV001", "94ND90NR", date(2024, 6, 11))


@pytest.mark.parametrize("number,service_id", [
    ("INV-001", "94ND90NR"),   # a hyphen would break the IRN apart
    ("", "94ND90NR"),
    ("INV 1", "94ND90NR"),
    ("INV001", "94ND90N"),     # service ID must be 8 characters
    ("INV001", "94ND90NR1"),
])
def test_irn_parts_are_checked(number, service_id):
    with pytest.raises(InvoiceError):
        build_irn(number, service_id, date(2026, 12, 19))


@pytest.mark.parametrize("irn", ["INV001-94ND90NR", "INV001-94ND90NR-20241399", "INV-1-94ND90NR-20240611", ""])
def test_malformed_irns_are_refused(irn):
    with pytest.raises(InvoiceError):
        parse_irn(irn)
