"""Balance proof: opening balance + movements = statement closing balance, or the difference is named."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Optional

from .integrity import fingerprint
from .money import dec


@dataclass(frozen=True)
class Proof:
    opening: Decimal
    money_in: Decimal
    money_out: Decimal
    expected: Decimal
    statement: Decimal
    difference: Decimal  # statement - expected
    state: str  # agrees | explained | differs


def prove(opening, movements: Iterable, statement, explained_difference: Optional[Decimal] = None) -> Proof:
    o, s = dec(opening), dec(statement)
    ms = [dec(m) for m in movements]
    money_in = sum((m for m in ms if m > 0), Decimal(0))
    money_out = sum((-m for m in ms if m < 0), Decimal(0))
    expected = o + money_in - money_out
    diff = s - expected
    if diff == 0:
        state = "agrees"
    elif explained_difference is not None and dec(explained_difference) == diff:
        state = "explained"  # a recorded reason that still matches today's difference
    else:
        state = "differs"
    return Proof(o, money_in, money_out, expected, s, diff, state)


def proof_signature(proof: Proof) -> str:
    """An attestation is valid only while this signature is unchanged. Any new movement or a new
    statement balance changes it, which is how stale attestations are caught."""
    return fingerprint({"o": proof.opening, "in": proof.money_in, "out": proof.money_out, "s": proof.statement})
