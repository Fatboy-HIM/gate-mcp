"""Matching a crypto sale to the bank credit it produced.

Score = 0.7 x amount closeness + 0.3 x timing, exactly as the prototype shows it. All arithmetic is
Decimal so a threshold is never decided by float noise.

plan_exact_matches() is deliberately strict, for the batch bar: it links a sale only when exactly
one unlinked credit has the same amount and the score is at least 0.95 with a clear lead. With an
exact amount that means the credit landed the same day or the next day (0.7 + 0.3 x 0.9 = 0.97;
two to three days gives 0.88). Anything with an amount difference, or two close candidates, stays
for a person to decide.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict, List, Sequence, Tuple

from .money import dec, div

D = Decimal


@dataclass(frozen=True)
class Candidate:
    id: str
    amount: Decimal  # naira
    on: date

    def __post_init__(self):
        object.__setattr__(self, "amount", dec(self.amount))


def _amount_score(sale: Decimal, credit: Decimal) -> Decimal:
    if sale <= 0:
        return D(0)
    r = div(abs(sale - credit), sale)
    if r == 0:
        return D(1)
    if r <= D("0.002"):
        return D("0.97")
    if r <= D("0.01"):
        return D("0.8")
    if r <= D("0.05"):
        return D("0.4")
    return D(0)


def _time_score(days: int) -> Decimal:
    if days < 0:
        return D(0)  # a credit cannot arrive before the sale
    if days == 0:
        return D(1)
    if days == 1:
        return D("0.9")
    if days <= 3:
        return D("0.6")
    if days <= 7:
        return D("0.2")
    return D(0)


def score_candidate(sale_amount, sale_on: date, credit: Candidate) -> Tuple[Decimal, Decimal, int]:
    """Return (score, credit - sale difference, days from sale to credit)."""
    sale = dec(sale_amount)
    a = _amount_score(sale, credit.amount)
    days = (credit.on - sale_on).days
    t = _time_score(days)
    score = D(0) if a == 0 else D("0.7") * a + D("0.3") * t
    return score, credit.amount - sale, days


def plan_exact_matches(sales: Sequence[Candidate], credits: Sequence[Candidate]) -> List[Tuple[str, str]]:
    used = set()
    plan: List[Tuple[str, str]] = []
    for s in sorted(sales, key=lambda x: (-x.amount, x.id)):
        scored = []
        for c in credits:
            if c.id in used:
                continue
            score, diff, days = score_candidate(s.amount, s.on, c)
            if score >= D("0.3"):
                scored.append((score, diff, c))
        scored.sort(key=lambda x: (-x[0], x[2].id))
        if not scored:
            continue
        best_score, best_diff, best = scored[0]
        lead = len(scored) == 1 or best_score - scored[1][0] >= D("0.15")
        if best_diff == 0 and best_score >= D("0.95") and lead:
            used.add(best.id)
            plan.append((s.id, best.id))
    return plan
