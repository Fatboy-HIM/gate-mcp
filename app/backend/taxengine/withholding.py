"""Withholding, stamp duty and VAT rates on virtual assets, with the dates they apply from.

Sources (read 28 Dec 2026):
- NRS Information Circular 2026/21, Guidelines on the Taxation of Virtual Assets, published 31 July 2026:
  para 8.1 (1% WHT on gross disposal proceeds, categories 1, 3 and 5; 10% WHT on passive income receipts;
  7.5% VAT on VASP service fees), para 6.3 and the Nigeria Tax Act 2025 Ninth Schedule item 33 (1.5% stamp
  duty, borne by the transferee), para 9.5(1) (no WHT on stablecoins), para 9.1.2 step 5 (WHT is on gross
  proceeds, and its naira value at the CBN rate on the withholding date is the taxpayer's credit).
- The circular states no start date. Para 8.0 says the rates apply "until revised by subsequent legislation,
  regulation or instrument issued by the Service". So each rate starts on the publication date and is kept in
  a dated table: a later circular adds a row, it does not overwrite the old one, and old disposals keep the
  rate that applied on their own date.
- WHT credit evidence: Deduction of Tax at Source (Withholding) Regulations 2024, reg. 8(1)-(3) and the Third
  Schedule. The person who suffered the deduction is credited when they hold a receipt for it, even if the
  deductor has not yet remitted it (reg. 8(3)), in force since 1 January 2025 (reg. 11(1)).
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Optional

from .money import dec, mul, to_kobo

CIRCULAR_2026_21 = date(2026, 7, 31)  # publication date of NRS Information Circular 2026/21


@dataclass(frozen=True)
class DatedRate:
    name: str
    rate: Decimal
    starts: date
    source: str


RATE_SCHEDULE = (
    DatedRate("wht_disposal", Decimal("0.01"), CIRCULAR_2026_21, "NRS Circular 2026/21 para 8.1"),
    DatedRate("wht_income", Decimal("0.10"), CIRCULAR_2026_21, "NRS Circular 2026/21 para 8.1"),
    DatedRate("stamp_duty", Decimal("0.015"), CIRCULAR_2026_21, "NRS Circular 2026/21 para 6.3; NTA 2025 Ninth Schedule item 33"),
    DatedRate("vat_fee", Decimal("0.075"), CIRCULAR_2026_21, "NRS Circular 2026/21 paras 6.2, 8.1; NTA 2025 s.148"),
)

WHT_CATEGORIES = frozenset({1, 3, 5})  # stablecoins (2) are not subject to the 1% (para 9.5(1))


def rate_on(name: str, on: date, schedule=RATE_SCHEDULE) -> Optional[DatedRate]:
    """The rate in force on a date: the latest row for that name that has started. None before the first row."""
    rows = [r for r in schedule if r.name == name and r.starts <= on]
    return max(rows, key=lambda r: r.starts) if rows else None


def _current(name):
    return rate_on(name, date.max).rate


# Today's figures, for display. Code that works on a dated event uses rate_on.
WHT_DISPOSAL_RATE = _current("wht_disposal")
WHT_INCOME_RATE = _current("wht_income")
STAMP_DUTY_RATE = _current("stamp_duty")


def net_units_after_stamp_duty(gross_units, on: Optional[date] = None) -> Decimal:
    """Units the buyer is left with after the platform takes the stamp duty in tokens."""
    r = rate_on("stamp_duty", on or date.max)
    return mul(dec(gross_units), Decimal(1) - (r.rate if r else Decimal(0)))


def disposal_wht(r) -> Decimal:
    """1% of gross naira proceeds for one disposal, rounded to the kobo. Nil outside the WHT categories, and nil
    before the rate applied."""
    if r.category not in WHT_CATEGORIES:
        return Decimal("0.00")
    dr = rate_on("wht_disposal", r.on)
    return to_kobo(mul(r.gross_ngn, dr.rate)) if dr else Decimal("0.00")


def expected_disposal_wht(results: Iterable) -> Decimal:
    """1% of gross naira proceeds for each disposal in a withholding category, rounded per disposal."""
    return sum((disposal_wht(r) for r in results), Decimal("0.00"))


def reconcile_wht(expected_ngn, reported_ngn) -> dict:
    """Compare what the rules say should have been withheld with what the receipts say was withheld."""
    e, r = dec(expected_ngn), dec(reported_ngn)
    diff = r - e
    state = "agrees" if diff == 0 else "platform_withheld_more" if diff > 0 else "platform_withheld_less"
    return {"expected_ngn": e, "reported_ngn": r, "difference_ngn": diff, "state": state}


# Third Schedule of the 2024 Regulations: what a WHT receipt shows. A credit is claimable only with a receipt.
RECEIPT_FIELDS = ("receipt_number", "receipt_date", "payer_name", "payer_tin", "amount_ngn")


def receipt_gaps(receipt: dict) -> list:
    """The receipt details that are missing. An empty list means the receipt supports a credit."""
    gaps = [f for f in RECEIPT_FIELDS
            if receipt.get(f) is None or (isinstance(receipt.get(f), str) and not receipt.get(f).strip())]
    if "amount_ngn" not in gaps and dec(receipt["amount_ngn"]) <= 0:
        gaps.append("amount_ngn")
    return gaps
