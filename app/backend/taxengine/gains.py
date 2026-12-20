"""Dollar-referenced gains (NRS Information Circular 2026/21, paras 9.1.2, 9.3 and 9.4).

For each disposal:
  1. cost base in USD comes from the lots consumed (FIFO, or weighted average if elected);
  2. proceeds in USD = naira received / NAFEM rate on the disposal date, or the USD fair market
     value for a swap;
  3. gain in USD = proceeds - cost (- fees, only if the caller says fees are deductible);
  4. gain in naira = USD gain x NAFEM rate on the disposal date, rounded once, to the kobo.

Lots are consumed chronologically: a sale can only use units acquired on or before its own date.
A sale that exceeds the units held is never given a zero cost. It is reported as a shortfall and
its uncovered part is left out of the gain, so the caller can block the return and ask for the
missing purchase.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Iterable, List, Optional, Tuple

from .money import dec, div, mul, to_kobo
from .rates import RateTable, MissingRate


class Method(str, Enum):
    FIFO = "FIFO"  # default (para 9.3.3(3))
    WAC = "WAC"  # weighted average, only if elected consistently from the start


@dataclass(frozen=True)
class Acquisition:
    id: str
    asset: str
    on: date
    units: Decimal  # units actually received, after any stamp duty taken in tokens
    cost_usd: Decimal
    rate: Optional[Decimal] = None  # naira per USD used to value it, when it was valued from naira
    origin: str = "purchase"  # purchase | swap | reward | other

    def __post_init__(self):
        object.__setattr__(self, "units", dec(self.units))
        object.__setattr__(self, "cost_usd", dec(self.cost_usd))
        if self.units <= 0:
            raise ValueError("acquisition %s: units must be positive" % self.id)
        if self.cost_usd < 0:
            raise ValueError("acquisition %s: cost cannot be negative" % self.id)


@dataclass(frozen=True)
class Disposal:
    id: str
    asset: str
    on: date
    units: Decimal
    proceeds_ngn: Optional[Decimal] = None  # sold for naira
    proceeds_usd: Optional[Decimal] = None  # swapped: USD fair market value of what was received
    fee_usd: Decimal = Decimal(0)
    category: int = 1  # token category 1 to 6 (para 5.0)
    # sale: a taxable disposal (the default).
    # gift: units leave with no consideration. No gain for the donor (circular 7.1 item 15); the lots are still used up.
    # convert: units are swapped one-for-one into a wrapped, bridged or receipt token of the same economic position
    #          (circular 10.1 to 10.2). Not a disposal: the cost of the lots used moves to the new token (carry_asset, carry_units).
    mode: str = "sale"
    carry_asset: str = ""
    carry_units: Optional[Decimal] = None

    def __post_init__(self):
        object.__setattr__(self, "units", dec(self.units))
        object.__setattr__(self, "fee_usd", dec(self.fee_usd))
        if self.units <= 0:
            raise ValueError("disposal %s: units must be positive" % self.id)
        if self.mode not in ("sale", "gift", "convert"):
            raise ValueError("disposal %s: mode must be sale, gift or convert" % self.id)
        if self.mode != "sale":
            if self.proceeds_ngn is not None or self.proceeds_usd is not None:
                raise ValueError("disposal %s: a %s has no proceeds" % (self.id, self.mode))
            if self.mode == "convert":
                if not self.carry_asset or self.carry_units is None or dec(self.carry_units) <= 0:
                    raise ValueError("disposal %s: a conversion needs the new asset and units" % self.id)
                object.__setattr__(self, "carry_units", dec(self.carry_units))
        elif (self.proceeds_ngn is None) == (self.proceeds_usd is None):
            raise ValueError("disposal %s: give exactly one of proceeds_ngn or proceeds_usd" % self.id)
        if self.proceeds_ngn is not None:
            object.__setattr__(self, "proceeds_ngn", dec(self.proceeds_ngn))
        if self.proceeds_usd is not None:
            object.__setattr__(self, "proceeds_usd", dec(self.proceeds_usd))
        if self.fee_usd < 0:
            raise ValueError("disposal %s: fee cannot be negative" % self.id)
        if self.category not in (1, 2, 3, 4, 5, 6):
            raise ValueError("disposal %s: category must be 1 to 6" % self.id)


@dataclass(frozen=True)
class LotUse:
    lot_id: str  # "POOL" for weighted-average consumption
    units: Decimal
    cost_usd: Decimal


@dataclass(frozen=True)
class DisposalResult:
    id: str
    asset: str
    on: date
    category: int
    units: Decimal
    rate: Decimal
    rate_date: date
    rate_carried: bool
    proceeds_usd: Decimal  # full proceeds
    covered_proceeds_usd: Decimal  # the part backed by units on record
    fee_usd: Decimal  # fee actually deducted (0 unless deduct_fees)
    cost_usd: Decimal
    gain_usd: Decimal
    gain_ngn: Decimal  # rounded to the kobo; negative for a loss
    gross_ngn: Decimal  # gross proceeds in naira (the base for 1% withholding)
    uses: Tuple[LotUse, ...]
    shortfall_units: Decimal
    mode: str = "sale"  # sale | gift | convert (see Disposal). Gifts and conversions carry no gain and no proceeds.

    @property
    def complete(self) -> bool:
        return self.shortfall_units == 0


@dataclass
class LotState:
    id: str
    asset: str
    on: date
    units: Decimal
    cost_usd: Decimal
    origin: str
    remaining: Decimal

    @property
    def sold(self) -> Decimal:
        return self.units - self.remaining

    @property
    def cost_remaining(self) -> Decimal:
        return div(mul(self.cost_usd, self.remaining), self.units)


@dataclass(frozen=True)
class Computation:
    disposals: Tuple[DisposalResult, ...]
    lots: Tuple[LotState, ...]
    method: Method
    deduct_fees: bool

    @property
    def shortfall_units(self) -> Decimal:
        return sum((d.shortfall_units for d in self.disposals), Decimal(0))

    @property
    def complete(self) -> bool:
        return self.shortfall_units == 0

    @property
    def net_gain_ngn(self) -> Decimal:
        return sum((d.gain_ngn for d in self.disposals), Decimal(0))


def purchase(id: str, asset: str, on: date, fiat_ngn, units_received, rates: RateTable, carry_back_days: int = 0) -> Acquisition:
    """Buy with naira. Cost base = naira paid / NAFEM rate on the buying date (para 9.1.2 step 1a).

    units_received must be the net units after the 1.5% stamp duty the platform takes in tokens
    (para 6.3); that duty is embedded in the cost base and is not deducted again (para 9.3.1).
    """
    rr = rates.resolve(on, carry_back_days)
    return Acquisition(id, asset, on, dec(units_received), div(fiat_ngn, rr.rate), rr.rate, "purchase")


def received_with_fmv(id: str, asset: str, on: date, units, fmv_usd, origin: str = "reward") -> Acquisition:
    """Units received at a known USD fair market value (a swap leg, or a reward with an
    observable value). The value becomes the cost base (paras 9.3.2, 9.3.3(1), 9.6)."""
    return Acquisition(id, asset, on, dec(units), dec(fmv_usd), None, origin)


def missing_rate_dates(dates: Iterable[date], rates: RateTable, carry_back_days: int = 0) -> List[date]:
    out = []
    for d in sorted(set(dates)):
        try:
            rates.resolve(d, carry_back_days)
        except MissingRate:
            out.append(d)
    return out


def _take_fifo(lots: List[LotState], need: Decimal):
    uses, cost = [], Decimal(0)
    for lot in lots:
        if need <= 0:
            break
        if lot.remaining <= 0:
            continue
        take = min(lot.remaining, need)
        c = div(mul(lot.cost_usd, take), lot.units)
        lot.remaining -= take
        need -= take
        uses.append(LotUse(lot.id, take, c))
        cost += c
    return uses, cost, need


def _take_wac(lots: List[LotState], need: Decimal):
    pool_units = sum((l.remaining for l in lots), Decimal(0))
    if pool_units <= 0:
        return [], Decimal(0), need
    pool_cost = sum((l.cost_remaining for l in lots if l.remaining > 0), Decimal(0))
    take = min(need, pool_units)
    cost = div(mul(pool_cost, take), pool_units)
    frac = div(take, pool_units)
    for l in lots:
        l.remaining -= mul(l.remaining, frac)
    return [LotUse("POOL", take, cost)], cost, need - take


def compute(
    acquisitions: Iterable[Acquisition],
    disposals: Iterable[Disposal],
    rates: RateTable,
    method: Method = Method.FIFO,
    deduct_fees: bool = False,
    carry_back_days: int = 0,
) -> Computation:
    """Compute every disposal. Raises MissingRate if a disposal date has no rate and carrying is off.

    deduct_fees defaults to False because the virtual-asset circular is silent on fees (open
    point 7 in docs/research/phase5). An accountant can switch it on.
    """
    acqs, disps = list(acquisitions), list(disposals)
    for kind, items in (("acquisition", acqs), ("disposal", disps)):
        ids = [i.id for i in items]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate %s id" % kind)
    method = Method(method)
    events = [(a.on, 0, a.id, a) for a in acqs] + [(d.on, 1, d.id, d) for d in disps]
    events.sort(key=lambda e: (e[0], e[1], e[2]))  # same-day acquisitions come first
    pools = {}
    all_lots: List[LotState] = []
    results: List[DisposalResult] = []
    for _, kind, _, ev in events:
        if kind == 0:
            lot = LotState(ev.id, ev.asset, ev.on, ev.units, ev.cost_usd, ev.origin, ev.units)
            pools.setdefault(ev.asset, []).append(lot)
            all_lots.append(lot)
            continue
        if ev.mode != "sale":  # no rate is needed: nothing is sold, so a missing rate must not block it
            uses, cost, short = (_take_wac if method is Method.WAC else _take_fifo)(pools.get(ev.asset, []), ev.units)
            if ev.mode == "convert" and uses:
                lot = LotState(ev.id + "-in", ev.carry_asset, ev.on, ev.carry_units, cost, "converted", ev.carry_units)
                pools.setdefault(ev.carry_asset, []).append(lot)
                all_lots.append(lot)
            zero = Decimal(0)
            results.append(DisposalResult(ev.id, ev.asset, ev.on, ev.category, ev.units, zero, ev.on, False, zero, zero, zero,
                                          cost, zero, zero, zero, tuple(uses), short, ev.mode))
            continue
        rr = rates.resolve(ev.on, carry_back_days)
        if ev.proceeds_ngn is not None:
            proceeds_usd = div(ev.proceeds_ngn, rr.rate)
            gross_ngn = to_kobo(ev.proceeds_ngn)
        else:
            proceeds_usd = ev.proceeds_usd
            gross_ngn = to_kobo(mul(proceeds_usd, rr.rate))
        take = _take_wac if method is Method.WAC else _take_fifo
        uses, cost, short = take(pools.get(ev.asset, []), ev.units)
        covered = ev.units - short
        share = div(covered, ev.units)
        covered_proceeds = mul(proceeds_usd, share)
        fee = mul(ev.fee_usd, share) if deduct_fees else Decimal(0)
        gain_usd = covered_proceeds - fee - cost
        results.append(DisposalResult(
            ev.id, ev.asset, ev.on, ev.category, ev.units, rr.rate, rr.rate_date, rr.carried,
            proceeds_usd, covered_proceeds, fee, cost, gain_usd, to_kobo(mul(gain_usd, rr.rate)),
            gross_ngn, tuple(uses), short,
        ))
    return Computation(tuple(results), tuple(all_lots), method, deduct_fees)
