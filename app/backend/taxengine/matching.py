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


# ── bank debits: what was this money for? ──
# A suggestion is made only when the evidence points one way. Anything unclear is left for a person.
import re  # noqa: E402

LABEL_CHARGES = "Bank charges"
LABEL_OWN = "Moved between my own accounts"
LABEL_BUY = "Paid for crypto"

# Specific phrases only. A bare "fee" would catch school fees and rent agent fees, which are not bank charges.
_CHARGE = re.compile(r"(?i)(sms\s*(alert|charge|fee|notification)|stamp\s*duty|\bvat\b|(account|acct|card)\s*maint|\bcot\b|commission\s*on\s*turnover"
                     r"|\bemtl\b|electronic\s*money\s*transfer\s*levy|(nip|transfer|ussd)\s*(charge|fee)|card\s*(issuance|replacement)\s*fee)")


@dataclass(frozen=True)
class Money:
    """One side of a possible pairing: a naira amount (always positive) on a day, in an account."""
    id: str
    amount: Decimal
    on: date
    account: str = ""
    text: str = ""

    def __post_init__(self):
        object.__setattr__(self, "amount", abs(dec(self.amount)))


def suggest_debit_labels(debits: Sequence[Money], purchases: Sequence[Money], other_credits: Sequence[Money]) -> Dict[str, Tuple[str, str]]:
    """Return {debit id: (label, reason in plain words)} for the debits the evidence settles.

    - a charge phrase in the narration (SMS alert, stamp duty, VAT ...): bank charges
    - one credit of the same amount in a different account within a day: a move between your own accounts
    - one crypto purchase of the same amount within three days: payment for crypto
    Each credit or purchase is used once, and two equally good candidates mean no suggestion."""
    out: Dict[str, Tuple[str, str]] = {}
    used_c: set = set()
    used_p: set = set()
    for d in sorted(debits, key=lambda x: (x.on, x.id)):
        if _CHARGE.search(d.text or ""):
            out[d.id] = (LABEL_CHARGES, "The narration reads like a bank charge.")
            continue
        own = [c for c in other_credits if c.id not in used_c and c.amount == d.amount and c.account != d.account and abs((c.on - d.on).days) <= 1]
        if len(own) == 1:
            used_c.add(own[0].id)
            out[d.id] = (LABEL_OWN, "The same amount arrived in %s on %s." % (own[0].account or "another account", own[0].on.isoformat()))
            continue
        if own:
            continue
        buys = [p for p in purchases if p.id not in used_p and p.amount == d.amount and abs((p.on - d.on).days) <= 3]
        if len(buys) == 1:
            used_p.add(buys[0].id)
            out[d.id] = (LABEL_BUY, "A crypto purchase of the same amount was recorded on %s." % buys[0].on.isoformat())
    return out
