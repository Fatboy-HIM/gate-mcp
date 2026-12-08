"""Dated CBN/NAFEM naira-per-dollar rates.

Circular 2026/21 paras 9.1.2 and 9.3.1 use "the CBN/NAFEM rate" on the acquisition and disposal
dates. Which published series and which of buy, sell or mid is not confirmed, so the table records
a source label and the engine never invents a rate: a missing date raises MissingRate unless the
caller explicitly allows carrying the previous published day forward, and a carried rate is flagged
so the report can disclose it.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Mapping

from .money import dec


class MissingRate(LookupError):
    def __init__(self, on: date):
        super().__init__("no NAFEM rate on file for %s" % on.isoformat())
        self.on = on


@dataclass(frozen=True)
class ResolvedRate:
    rate: object  # Decimal, naira per US dollar
    rate_date: date  # the day the rate was published for
    carried: bool  # True when rate_date != the requested date


class RateTable:
    def __init__(self, rates: Mapping[date, object], source: str = "unspecified"):
        clean = {}
        for d, r in rates.items():
            if not isinstance(d, date):
                raise TypeError("rate keys must be datetime.date")
            v = dec(r)
            if v <= 0:
                raise ValueError("rate for %s must be positive" % d.isoformat())
            clean[d] = v
        self._rates = clean
        self.source = source

    def __len__(self):
        return len(self._rates)

    def resolve(self, on: date, carry_back_days: int = 0) -> ResolvedRate:
        if on in self._rates:
            return ResolvedRate(self._rates[on], on, False)
        for n in range(1, carry_back_days + 1):
            d = on - timedelta(days=n)
            if d in self._rates:
                return ResolvedRate(self._rates[d], d, True)
        raise MissingRate(on)
