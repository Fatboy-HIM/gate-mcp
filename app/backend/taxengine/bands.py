"""Progressive income-tax bands for individuals.

Source: Nigeria Tax Act 2025, Fourth Schedule, from a bill copy cross-checked with a PwC summary.
The certified text has not been read, so treat BANDS_NTA_2025 as "verified from secondary sources".
Virtual-asset gains are added to other income and taxed on these bands (circular 2026/21 para 8.1).
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional, Tuple

from .money import dec, mul, to_kobo

# (upper bound in naira or None for "above", rate)
BANDS_NTA_2025: Tuple[Tuple[Optional[Decimal], Decimal], ...] = (
    (Decimal("800000"), Decimal("0")),
    (Decimal("3000000"), Decimal("0.15")),
    (Decimal("12000000"), Decimal("0.18")),
    (Decimal("25000000"), Decimal("0.21")),
    (Decimal("50000000"), Decimal("0.23")),
    (None, Decimal("0.25")),
)


@dataclass(frozen=True)
class BandRow:
    lower: Decimal
    upper: Optional[Decimal]
    rate: Decimal
    income_in_band: Decimal
    tax: Decimal


@dataclass(frozen=True)
class TaxResult:
    rows: Tuple[BandRow, ...]
    tax: Decimal


def tax_on(income_ngn, bands=BANDS_NTA_2025) -> TaxResult:
    income = dec(income_ngn)
    if income < 0:
        raise ValueError("income cannot be negative")
    rows: List[BandRow] = []
    lower = Decimal(0)
    total = Decimal(0)
    for upper, rate in bands:
        top = income if upper is None else min(income, upper)
        slice_ = max(Decimal(0), top - lower)
        if slice_ > 0:
            t = to_kobo(mul(slice_, rate))
            rows.append(BandRow(lower, upper, rate, slice_, t))
            total += t
        if upper is None or income <= upper:
            break
        lower = upper
    return TaxResult(tuple(rows), total)
