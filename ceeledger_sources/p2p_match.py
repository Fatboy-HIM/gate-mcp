"""Match P2P / off-ramp events to Nigerian bank-statement rows.

A SELL on a P2P platform should show as a naira CREDIT in the bank; a BUY as a DEBIT. We match on
amount (kobo-exact, then within a small tolerance), time window, and the platform's order reference
when the narration contains it. Output is ranked candidates, never an automatic merge.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Iterable, Optional

from .core.models import Kind, LedgerEvent, Side


@dataclass
class BankRow:
    id: str
    ts: datetime
    amount: Decimal               # positive
    direction: str                # "credit" | "debit"
    narration: str = ""


@dataclass
class Match:
    event: LedgerEvent
    row: Optional[BankRow]
    score: float
    reasons: list[str] = field(default_factory=list)

    @property
    def confident(self) -> bool:
        return self.row is not None and self.score >= 0.9


def match_p2p(events: Iterable[LedgerEvent], rows: Iterable[BankRow], window: timedelta = timedelta(hours=6),
              tolerance: Decimal = Decimal("0.005")) -> list[Match]:
    pool = list(rows)
    used: set[str] = set()
    out: list[Match] = []
    for ev in sorted(events, key=lambda e: e.ts):
        if ev.kind not in (Kind.P2P_ORDER, Kind.FIAT_DEPOSIT, Kind.FIAT_WITHDRAWAL, Kind.CONVERT):
            continue
        if ev.quote_asset != "NGN" or ev.quote_qty is None or ev.status != "completed":
            continue
        want = "credit" if (ev.side == Side.SELL or ev.kind == Kind.FIAT_DEPOSIT) else "debit"
        best: Optional[Match] = None
        for r in pool:
            if r.id in used or r.direction != want:
                continue
            dt = abs((r.ts - ev.ts).total_seconds())
            if dt > window.total_seconds():
                continue
            diff = abs(r.amount - ev.quote_qty)
            if diff > ev.quote_qty * tolerance:
                continue
            reasons, score = [], 0.0
            if diff == 0:
                score += 0.6; reasons.append("amount exact")
            else:
                score += 0.4; reasons.append(f"amount within {diff} NGN")
            score += 0.3 * max(0.0, 1 - dt / window.total_seconds())
            if ev.payment_reference and ev.payment_reference.lower() in r.narration.lower():
                score += 0.2; reasons.append("reference in narration")
            if ev.counterparty and ev.counterparty.lower() in r.narration.lower():
                score += 0.1; reasons.append("counterparty in narration")
            m = Match(ev, r, round(min(score, 1.0), 3), reasons)
            if best is None or m.score > best.score:
                best = m
        if best:
            used.add(best.row.id)       # type: ignore[union-attr]
            out.append(best)
        else:
            out.append(Match(ev, None, 0.0, ["no bank row within window"]))
    return out
