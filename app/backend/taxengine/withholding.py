"""Withholding and stamp duty (NRS Information Circular 2026/21, paras 6.3, 8.1, 9.1.2 step 5)."""
from decimal import Decimal
from typing import Iterable

from .money import dec, mul, to_kobo

WHT_DISPOSAL_RATE = Decimal("0.01")  # 1% of gross proceeds on disposal, categories 1, 3 and 5 only
WHT_INCOME_RATE = Decimal("0.10")  # 10% on passive income receipts (staking, mining, airdrops, DeFi yield)
STAMP_DUTY_RATE = Decimal("0.015")  # 1.5%, borne by the token transferee, taken in tokens by the platform
WHT_CATEGORIES = frozenset({1, 3, 5})  # stablecoins (2) are not subject to the 1%


def net_units_after_stamp_duty(gross_units) -> Decimal:
    """Units the buyer is left with after the platform takes 1.5% in tokens."""
    return mul(dec(gross_units), Decimal(1) - STAMP_DUTY_RATE)


def expected_disposal_wht(results: Iterable) -> Decimal:
    """1% of gross naira proceeds for each disposal in a withholding category, rounded per disposal."""
    total = Decimal(0)
    for r in results:
        if r.category in WHT_CATEGORIES:
            total += to_kobo(mul(r.gross_ngn, WHT_DISPOSAL_RATE))
    return total


def reconcile_wht(expected_ngn, reported_ngn) -> dict:
    """Compare what the rules say should have been withheld with what the platform certificate says."""
    e, r = dec(expected_ngn), dec(reported_ngn)
    diff = r - e
    state = "agrees" if diff == 0 else "platform_withheld_more" if diff > 0 else "platform_withheld_less"
    return {"expected_ngn": e, "reported_ngn": r, "difference_ngn": diff, "state": state}
