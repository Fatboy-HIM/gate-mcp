"""Year-end netting and loss carry-forward (NRS Information Circular 2026/21, para 9.4).

Each disposal is worked out in USD, converted at its own date's rate, and the naira amounts are
netted for the year (9.4(1)-(3)). Virtual-asset losses offset only virtual-asset gains and carry
forward without limit (9.4(5)-(9)).
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Iterable, List, Mapping

from .money import dec


@dataclass(frozen=True)
class YearNet:
    year: int
    gains_ngn: Decimal  # sum of positive disposals
    losses_ngn: Decimal  # sum of negative disposals, as a positive number
    net_ngn: Decimal
    disposals: int


@dataclass(frozen=True)
class YearTax:
    year: int
    net_ngn: Decimal
    loss_used_ngn: Decimal
    loss_added_ngn: Decimal
    loss_carried_ngn: Decimal  # carried into the next year
    taxable_gain_ngn: Decimal


def net_by_year(results: Iterable) -> Dict[int, YearNet]:
    acc: Dict[int, List[Decimal]] = {}
    for r in results:
        if getattr(r, "mode", "sale") != "sale":  # gifts and conversions are not disposals for tax
            continue
        row = acc.setdefault(r.on.year, [Decimal(0), Decimal(0), 0])
        if r.gain_ngn >= 0:
            row[0] += r.gain_ngn
        else:
            row[1] += -r.gain_ngn
        row[2] += 1
    return {y: YearNet(y, g, l, g - l, n) for y, (g, l, n) in sorted(acc.items())}


def apply_loss_carry_forward(nets: Mapping[int, YearNet], opening_loss_ngn=Decimal(0)) -> List[YearTax]:
    carried = dec(opening_loss_ngn)
    if carried < 0:
        raise ValueError("opening loss must be zero or positive")
    out = []
    for year in sorted(nets):
        net = nets[year].net_ngn
        if net < 0:
            added, used, taxable = -net, Decimal(0), Decimal(0)
            carried += added
        else:
            added = Decimal(0)
            used = min(carried, net)
            taxable = net - used
            carried -= used
        out.append(YearTax(year, net, used, added, carried, taxable))
    return out
