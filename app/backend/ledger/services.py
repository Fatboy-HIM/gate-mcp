"""Business logic. Views stay thin; every rule worth testing lives here.

All money is Decimal. Anything that changes the books writes an audit entry in the same request,
and nothing changes once a workspace is locked by an approved sign-off.
"""
import dataclasses
import hashlib
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from taxengine import (
    LABEL_BUY, Candidate, Disposal, Method, Money, RateTable, apply_loss_carry_forward, compute, disposal_wht, expected_disposal_wht, reconcile_wht,
    fingerprint, net_by_year, plan_exact_matches, proof_signature, prove, purchase, received_with_fmv, score_candidate, suggest_debit_labels, tax_on, to_kobo,
)
from taxengine.annual import YearNet
from taxengine.gains import missing_rate_dates
from taxengine.money import dec, div, mul

from . import audit
from .models import (
    Account, Attestation, BalanceStatement, BreakReason, Invitation, Match, Membership, NafemRate, Resolution, SignOff, Transaction, Workspace,
    WhtReceipt,
)
from .reference import platform as platform_info

RULEPACK = "ng-pit-2026.12.28-proto"  # bump when a rule changes: it is part of every fingerprint
MIN_REASON = 8


class Refused(Exception):
    """A rule stopped the action. The message is safe to show the user."""
    def __init__(self, message, code="refused"):
        super().__init__(message)
        self.code = code


def to_json(o):
    if isinstance(o, Decimal):
        return format(o, "f")
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return {f.name: to_json(getattr(o, f.name)) for f in dataclasses.fields(o)}
    if isinstance(o, dict):
        return {str(k): to_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [to_json(x) for x in o]
    return o


def ensure_unlocked(ws):
    so = SignOff.objects.filter(workspace=ws).first()
    if so and so.locked:
        raise Refused("This return is signed off and locked. Reopen the sign-off, with a reason, to change it.", "locked")


# ── rates and engine inputs ──
# Two rates, each for its own job (decided with the owner on 20 Dec 2026, after checking the rules):
#   * the official CBN rate for the day (NFEM, called NAFEM in NRS Circular 2026/21) values every tax figure, because the circular
#     (paras 9.1.1, 9.1.2, 9.3.1, 9.4) and Nigeria Tax Act 2025 s.20(4) name it;
#   * the rate the person's own record shows (Transaction.own_rate, or the price of a dollar stablecoin) is kept and shown beside
#     it, with the naira gap between the two. It never changes a tax figure. In the accounts, IAS 21 para 28 calls that gap an
#     exchange difference only when dollars held in an account are converted to naira. For a coin sold for naira there is no
#     foreign-currency item to settle (IFRIC agenda decision, June 2019: crypto is IAS 38 or IAS 2), so the gap is part of the
#     gain or loss on the sale. No NRS or CBN guidance treats a stablecoin's naira price as a naira-per-dollar rate, so it is
#     only ever shown, labelled as a trade price.
DOLLAR_STABLECOINS = ("USDT", "USDC")


def own_rate_of(t):
    """The naira-per-dollar rate the person's own record shows for a transaction, and where it came from, or (None, None)."""
    if t.own_rate is not None:
        return t.own_rate, "record"
    if t.asset.upper() in DOLLAR_STABLECOINS and t.fiat_amount and t.units and t.kind in ("buy", "sale", "p2p_sale"):
        return div(abs(t.fiat_amount), t.units), "stablecoin"
    return None, None


def official_rate_rows(dates):
    return {r.on: r for r in NafemRate.objects.filter(on__in=set(dates))}


def rate_gap_ngn(naira, own, official):
    """Naira actually received or paid, less what the same dollars are worth at the official rate. Positive: the person's
    rate was better than the official one for a sale (more naira), or worse for a purchase (more naira paid)."""
    if not naira or not own or not official:
        return None
    return to_kobo(dec(abs(naira)) - mul(div(abs(naira), own), official))


def rate_table(ws=None):
    return RateTable({r.on: r.naira_per_usd for r in NafemRate.objects.all()}, "NAFEM table")


def build_inputs(ws):
    rates = rate_table()
    carry = ws.carry_back_days
    acqs, disps, problems = [], [], []
    needed = []
    for t in ws.transactions.all():
        if t.kind == "buy":
            if t.fiat_amount is not None:
                needed.append(t.occurred_on)
            elif t.usd_amount is None:
                problems.append({"tx": t.pk, "problem": "A purchase needs the naira paid or its dollar value."})
        elif t.kind in ("sale", "p2p_sale", "swap"):
            needed.append(t.occurred_on)
        elif t.kind == "reward":
            if t.usd_amount:  # its naira income is its dollar value at the official rate for the day (circular para 9.6(1))
                needed.append(t.occurred_on)
            elif not t.no_market_value:
                problems.append({"tx": t.pk, "problem": REWARD_NEEDS_VALUE})
        elif t.kind == "gift_in" and t.usd_amount is None:
            problems.append({"tx": t.pk, "problem": GIFT_NEEDS_COST})
    missing = missing_rate_dates(needed, rates, carry)
    if missing:
        return {"missing_rates": missing, "problems": problems, "rates": rates}
    for t in ws.transactions.all():
        if t.kind == "buy":
            if t.fiat_amount is not None:
                acqs.append(purchase(t.tag, t.asset, t.occurred_on, t.fiat_amount, t.units, rates, carry))
            elif t.usd_amount is not None:
                acqs.append(received_with_fmv(t.tag, t.asset, t.occurred_on, t.units, t.usd_amount, "purchase"))
        elif t.kind == "reward":
            acqs.append(received_with_fmv(t.tag, t.asset, t.occurred_on, t.units, t.usd_amount or Decimal(0), "reward"))
        elif t.kind in ("sale", "p2p_sale"):
            disps.append(Disposal(t.tag, t.asset, t.occurred_on, t.units, proceeds_ngn=t.fiat_amount, fee_usd=t.fee_usd, category=t.category,
                                  market_usd=t.market_usd if t.connected_person else None))
        elif t.kind == "swap":
            disps.append(Disposal(t.tag, t.asset, t.occurred_on, t.units, proceeds_usd=t.usd_amount, fee_usd=t.fee_usd, category=t.category,
                                  market_usd=t.market_usd if t.connected_person else None))
            acqs.append(received_with_fmv(t.tag + "-in", t.counter_asset, t.occurred_on, t.counter_units, t.usd_amount, "swap"))
        elif t.kind == "gift_in" and t.usd_amount is not None:  # without a cost it is a problem, and the run is blocked
            # No tax for the giver or the receiver at the time (circular para 7.1 item 15). The receiver's cost is the price of the
            # giver's last arm's-length purchase, or the market value on the day if that can't be found (NTA 2025 s.36(2)).
            acqs.append(received_with_fmv(t.tag, t.asset, t.occurred_on, t.units, t.usd_amount, "gift"))
        elif t.kind == "gift_out":
            disps.append(Disposal(t.tag, t.asset, t.occurred_on, t.units, proceeds_usd=Decimal(0), category=t.category, gift=True))
    return {"acqs": acqs, "disps": disps, "problems": problems, "rates": rates, "missing_rates": []}


GIFT_NEEDS_COST = ("A gift you received needs its dollar cost: what the giver last paid in an arm's-length deal, or its market value "
                   "on the day if that can't be found (Nigeria Tax Act 2025 s.36(2)).")

REWARD_NEEDS_VALUE = ("A reward needs its dollar value on the day it became yours, or a note that it had no market price that day. "
                      "Its value that day is income (NRS Circular 2026/21 paras 6.1.1(3), 9.5(4) and 9.6).")


def reward_income(ws, rates):
    """Staking, mining, DeFi and airdrop rewards as income, one row per receipt.

    NRS Circular 2026/21: rewards are taxable income on the date of receipt, not when sold (paras 6.1.1(2), 9.5(4)); income is
    recognised on the day the person gets unrestricted ownership or control (6.1.1(3)); the amount is the dollar fair market value
    that day, converted to naira at the CBN rate for that day (9.6(1)); and the same value becomes the coins' cost, so it is not
    taxed again on sale (9.6(2), already done by the lot built in build_inputs). A reward with no active market, bid price or way to
    redeem it that day is nil at receipt, with a nil cost (9.6(4)). Call only once every reward date has an official rate."""
    rows = []
    for t in ws.transactions.filter(kind="reward").order_by("occurred_on", "id"):
        row = {"tx": t.pk, "on": t.occurred_on, "asset": t.asset, "units": t.units, "usd": t.usd_amount, "description": t.description,
               "no_market_value": not t.usd_amount, "rate": None, "rate_date": None, "rate_carried": False, "income_ngn": Decimal("0.00")}
        if t.usd_amount:
            rr = rates.resolve(t.occurred_on, ws.carry_back_days)
            row.update(rate=rr.rate, rate_date=rr.rate_date, rate_carried=rr.carried, income_ngn=to_kobo(mul(t.usd_amount, rr.rate)))
        rows.append(row)
    return rows


def run_engine(ws):
    inp = build_inputs(ws)
    if inp["missing_rates"] or inp["problems"]:
        return {"blocked": True, "missing_rates": inp["missing_rates"], "problems": inp["problems"], "computation": None}
    comp = compute(inp["acqs"], inp["disps"], inp["rates"], Method(ws.method), ws.deduct_fees, ws.carry_back_days)
    return {"blocked": not comp.complete, "missing_rates": [], "problems": [], "computation": comp, "rates": inp["rates"]}


def lineage(comp, txs=None):
    txs = txs or {}
    lots = []
    for l in comp.lots:
        used = [{"sale": d.id, "on": d.on, "units": u.units, "cost_usd": u.cost_usd}
                for d in comp.disposals for u in d.uses if u.lot_id == l.id]
        t = txs.get(l.id.removesuffix("-in"))
        lots.append({"lot": l.id, "asset": l.asset, "acquired": l.on, "origin": l.origin, "units": l.units,
                     "cost_usd": l.cost_usd, "sold": l.sold, "remaining": l.remaining, "used_by": used,
                     "description": t.description if t else ""})
    return lots


def workspace_rates(ws):
    """Every date the books need a dollar rate for, with the official rate on file (or that it is missing) and any rate the
    person's own records show for that day. Read-only: official rates are loaded by staff from CBN's published figures."""
    days = {}
    for t in ws.transactions.select_related("account"):
        needs_official = ((t.kind == "buy" and t.fiat_amount is not None) or t.kind in ("sale", "p2p_sale", "swap")
                          or (t.kind == "reward" and bool(t.usd_amount)))
        own, src = own_rate_of(t)
        if not needs_official and own is None:
            continue
        day = days.setdefault(t.occurred_on, {"on": t.occurred_on, "needed": False, "own": []})
        day["needed"] = day["needed"] or needs_official
        if own is not None:
            day["own"].append({"tx": t.pk, "description": t.description or t.get_kind_display(), "account": t.account.name,
                               "rate": to_kobo(own), "source": src})
    table = rate_table()
    official = official_rate_rows(days)
    rows = []
    for on in sorted(days, reverse=True):
        day = days[on]
        try:
            rr = table.resolve(on, ws.carry_back_days)
            src = official.get(rr.rate_date) or NafemRate.objects.filter(on=rr.rate_date).first()
            day["official"] = {"rate": rr.rate, "on": rr.rate_date, "carried": rr.carried, "source": src.source if src else "",
                               "substitute": bool(src and src.is_substitute)}
        except Exception:  # MissingRate
            day["official"] = None
        for o in day["own"]:
            o["gap_per_usd"] = to_kobo(o["rate"] - day["official"]["rate"]) if day["official"] else None
        rows.append(day)
    qs = NafemRate.objects.order_by("on")
    first, last = qs.first(), qs.last()
    return to_json({"rows": rows, "missing": sum(1 for r in rows if r["needed"] and r["official"] is None),
                    "table": {"count": qs.count(), "first": first.on if first else None, "last": last.on if last else None,
                              "latest": {"on": last.on, "rate": last.naira_per_usd, "source": last.source} if last else None}})


def gains_report(ws):
    run = run_engine(ws)
    out = {"method": ws.method, "deduct_fees": ws.deduct_fees, "carry_back_days": ws.carry_back_days,
           "first_dollar_year": ws.first_dollar_year, "method_locked": ws.method_locked_at is not None,
           "blocked": run["blocked"], "missing_rates": run["missing_rates"], "problems": run["problems"],
           "rulepack": RULEPACK, "taxpayer_type": ws.taxpayer_type}
    comp = run["computation"]
    if comp is None:
        return to_json(out)
    rewards = reward_income(ws, run["rates"])
    reward_by_year = {}
    for r in rewards:
        reward_by_year[r["on"].year] = reward_by_year.get(r["on"].year, Decimal(0)) + r["income_ngn"]
    txs = {t.tag: t for t in ws.transactions.select_related("account")}
    creator = {tag for tag, t in txs.items() if t.category == 5 and t.nft_role == "creator"}
    # A creator's NFT sale is business income (circular para 9.5(5)), so it stays out of the virtual-asset gains and their loss rule.
    va = [d for d in comp.disposals if not d.gift and d.id not in creator]
    va_ids = {d.id for d in va}
    nft_business = [d for d in comp.disposals if d.id in creator]
    nft_by_year = {}
    for d in nft_business:
        nft_by_year[d.on.year] = nft_by_year.get(d.on.year, Decimal(0)) + d.gain_ngn
    nets = net_by_year(va)
    for y in list(reward_by_year) + list(nft_by_year):  # a year with rewards and no sales still has income to report
        nets.setdefault(y, YearNet(y, Decimal(0), Decimal(0), Decimal(0), 0))
    nets = dict(sorted(nets.items()))
    # Crypto losses are set only against crypto gains (circular para 9.4, NTA 2025 s.28(3)(b)(iv)), so reward income stays out of
    # the loss carry-forward and is added to income after it.
    taxes = apply_loss_carry_forward(nets)
    other = ws.other_income_ngn
    off = {tag for tag, t in txs.items() if t.off_platform}
    receipts = {r.transaction.tag: r for r in WhtReceipt.objects.filter(workspace=ws).select_related("transaction")}
    years = []
    for yt in taxes:
        rw = reward_by_year.get(yt.year, Decimal(0))
        nft = nft_by_year.get(yt.year, Decimal(0))
        with_g = tax_on(other + rw + nft + yt.taxable_gain_ngn).tax
        without = tax_on(other).tax
        # 1% is withheld only by a registered platform (para 8.1). A trade made directly with a person has no one to withhold it
        # (para 8.2, Category C), so there is nothing to credit for it. A creator's NFT sale is business income, not a disposal
        # the 1% falls on (table 7.1 item 12).
        in_year = [d for d in va if d.on.year == yt.year and d.id not in off]
        wht = expected_disposal_wht(in_year)
        # Only withholding backed by a receipt can be credited (WHT Regulations 2024 reg. 8; circular para 9.4(4)).
        claimable = sum((receipts[d.id].amount_ngn for d in comp.disposals if d.on.year == yt.year and d.id in receipts), Decimal("0.00"))
        missing_proof = sum(1 for d in in_year if disposal_wht(d) > 0 and d.id not in receipts)
        extra = with_g - without
        # Personal income tax bands and the dollar method are all the engine knows. A company is taxed differently, and a year before the
        # method applies falls under the earlier rules, so no tax figure is given for either: the gain itself is still shown.
        early = yt.year < ws.first_dollar_year
        figures = ws.taxpayer_type == "company" or early
        years.append({**dataclasses.asdict(nets[yt.year]), **{k: v for k, v in dataclasses.asdict(yt).items() if k != "year"},
                      "tax_with_gain_ngn": None if figures else with_g, "tax_without_gain_ngn": None if figures else without,
                      "extra_tax_ngn": None if figures else extra, "expected_wht_ngn": None if figures else wht,
                      "claimable_wht_ngn": None if figures else claimable, "wht_missing_proof": missing_proof,
                      "wht_check": None if figures else reconcile_wht(wht, claimable),
                      # negative means the withholding with receipts exceeds the extra tax: a refund
                      "balance_ngn": None if figures else extra - claimable,
                      "reward_income_ngn": rw, "nft_business_income_ngn": nft, "before_start_year": early})
    sources = official_rate_rows([d.rate_date for d in comp.disposals])
    rows, gap_total = [], Decimal(0)
    for d in comp.disposals:
        t = txs.get(d.id)
        own, own_src = own_rate_of(t) if t else (None, None)
        src = sources.get(d.rate_date)
        gap = rate_gap_ngn(t.fiat_amount, own, d.rate) if t and t.fiat_amount else None
        gap_total += gap or 0
        rc = receipts.get(d.id)
        expected = disposal_wht(d) if (d.id in va_ids and d.id not in off) else Decimal("0.00")
        acct = t.account if t else None
        rows.append(dataclasses.asdict(d) | {
            "complete": d.complete, "rate_source": src.source if src else "", "rate_substitute": bool(src and src.is_substitute),
            "own_rate": own, "own_rate_source": own_src, "rate_gap_ngn": gap, "description": t.description if t else "",
            "off_platform": d.id in off, "connected_person": bool(t and t.connected_person), "nft_role": t.nft_role if t else "",
            "business_income": d.id in creator, "tx": t.pk if t else None,
            "expected_wht_ngn": expected, "wht_receipt": wht_receipt_json(rc) if rc else None,
            "wht_missing_proof": expected > 0 and rc is None,
            "platform": platform_info(acct.platform) if acct and acct.platform else None})
    warnings = ["The circular states no start date for the dollar-referenced method, so the first year it applies is a setting you can change.",
                "Prices must come from an aggregator the NRS has approved, and no list of approved aggregators has been published yet."]
    if any(d.valued_at_market for d in comp.disposals):
        warnings.append("A loss on a deal with a connected person is worked out on market value, not the price agreed (circular para 9.4(9)).")
    if any(t.connected_person for t in txs.values()):
        warnings.append("A gain on a deal with a connected person keeps the price agreed. If that price was not at arm's length, the Nigeria "
                        "Tax Act 2025 s.36(1)(a) uses market value instead, so ask your accountant.")
    if nft_business:
        warnings.append("An NFT creator's sales are business income (circular para 9.5(5)). The figure here is the sale less the NFT's own "
                        "cost; your other business costs are not in Cee Ledger, and VAT may be due on the sale (table 7.1 item 12).")
    if any(not r["no_market_value"] for r in rewards):
        warnings.append("A registered platform that pays a reward should take 10% tax from it first (circular para 8.1). Cee Ledger does not "
                        "credit that yet, so give your accountant the platform's statement of any tax it took.")
    out.update({
        "disposals": rows, "rate_gap_total_ngn": to_kobo(gap_total),
        "lineage": lineage(comp, txs), "years": years, "shortfall_units": comp.shortfall_units,
        "rewards": rewards, "self_reported": self_reported_totals(txs, comp.disposals),
        "gifts": [{"tx": t.pk, "on": t.occurred_on, "kind": t.kind, "asset": t.asset, "units": t.units, "cost_usd": t.usd_amount,
                   "description": t.description} for t in txs.values() if t.kind in ("gift_in", "gift_out")],
        "fees": fee_summary(txs.values()),
        "platforms": platform_summary(ws),
        "substituted_rates": [r.on for r in NafemRate.objects.filter(is_substitute=True)],
        "warnings": warnings,
    })
    return to_json(out)


def wht_receipt_json(r):
    return {"id": r.pk, "tx": r.transaction_id, "receipt_number": r.receipt_number, "receipt_date": r.receipt_date,
            "payer_name": r.payer_name, "payer_tin": r.payer_tin, "period": r.period, "amount_ngn": r.amount_ngn,
            "remitted_on": r.remitted_on, "kept_at": r.kept_at, "by": r.by.get_username(), "at": r.at}


def fee_summary(txs):
    """Fees by year, with the VAT that platform statements show inside them (circular paras 6.2(2), 8.1: 7.5% VAT on a VASP's
    fees, none on the transfer itself). Fees with no VAT figure are counted, because the app does not guess the VAT in them."""
    out = {}
    for t in txs:
        if not t.fee_usd:
            continue
        row = out.setdefault(t.occurred_on.year, {"year": t.occurred_on.year, "fees_usd": Decimal(0), "vat_usd": Decimal(0),
                                                    "fees": 0, "fees_without_vat_figure": 0})
        row["fees_usd"] += t.fee_usd
        row["vat_usd"] += t.fee_vat_usd
        row["fees"] += 1
        row["fees_without_vat_figure"] += 0 if t.fee_vat_usd else 1
    return [out[y] for y in sorted(out)]


def platform_summary(ws):
    """Each exchange account with its SEC Nigeria status, as the reference list in ledger/reference.py records it."""
    rows = []
    for a in ws.accounts.filter(archived=False).order_by("name"):
        if a.kind == "bank":
            continue
        info = platform_info(a.platform) if a.platform else None
        rows.append({"account": a.pk, "name": a.name, "kind": a.kind, "platform": info})
    return rows


def save_wht_receipt(ws, user, t, data):
    """Record (or replace) the receipt for tax withheld on one disposal. Withholding is credited only with a receipt
    (WHT Regulations 2024 reg. 8), so every field the Third Schedule lists is required here except the remittance date."""
    ensure_unlocked(ws)
    if t.kind not in ("sale", "p2p_sale", "swap"):
        raise Refused("A withholding receipt belongs to a sale or a swap.", "invalid")
    if t.off_platform:
        raise Refused("Nobody withholds tax on a trade made directly with a person (circular para 8.2), so there is no receipt to add.", "invalid")
    from taxengine import receipt_gaps
    gaps = receipt_gaps(data)
    if gaps:
        raise Refused("The receipt needs: %s." % ", ".join(g.replace("_", " ") for g in gaps), "invalid")
    fields = {k: data[k] for k in ("receipt_number", "receipt_date", "payer_name", "payer_tin", "amount_ngn")}
    fields.update({k: data.get(k) or ("" if k != "remitted_on" else None) for k in ("period", "remitted_on", "kept_at")})
    old = WhtReceipt.objects.filter(transaction=t).first()
    with transaction.atomic():
        if old:
            for k, v in fields.items():
                setattr(old, k, v)
            old.by = user
            old.full_clean()
            old.save()
            r = old
        else:
            r = WhtReceipt(workspace=ws, transaction=t, by=user, **fields)
            r.full_clean()
            r.save()
        audit.append(ws, user, "Recorded a withholding tax receipt" if not old else "Changed a withholding tax receipt",
                     {"tx": t.pk, "receipt_number": r.receipt_number, "amount_ngn": r.amount_ngn})
    return r


def remove_wht_receipt(ws, user, t):
    ensure_unlocked(ws)
    r = WhtReceipt.objects.filter(transaction=t).first()
    if r is None:
        raise Refused("This sale has no receipt on record.", "invalid")
    with transaction.atomic():
        audit.append(ws, user, "Removed a withholding tax receipt", {"tx": t.pk, "receipt_number": r.receipt_number, "amount_ngn": r.amount_ngn})
        r.delete()


def set_reward_value(ws, user, t, usd):
    """usd is the dollar value on the day received, or None for a reward with no market price that day (para 9.6(4))."""
    ensure_unlocked(ws)
    if usd is not None and usd <= 0:
        raise Refused("Enter a dollar value above zero, or mark that it had no market price that day.", "invalid")
    before = {"usd_amount": t.usd_amount, "no_market_value": t.no_market_value}
    t.usd_amount, t.no_market_value = (to_kobo(usd), False) if usd is not None else (None, True)
    t.save(update_fields=["usd_amount", "no_market_value"])
    audit.append(ws, user, "Set the value of a reward", {"tx": t.pk, "from": before,
                                                           "to": {"usd_amount": t.usd_amount, "no_market_value": t.no_market_value}})


def self_reported_totals(txs, disposals):
    """Year totals of trades made directly with another person (circular para 8.2, Category C). No platform reports them or
    withholds tax on them, so the person declares them on their own annual return. Sales and swaps carry their gain or loss in
    naira at the official rate, as every other disposal does; purchases carry the naira paid."""
    out = {}
    blank = lambda y: {"year": y, "sales": 0, "proceeds_ngn": Decimal(0), "gain_ngn": Decimal(0), "purchases": 0, "paid_ngn": Decimal(0)}
    for d in disposals:
        t = txs.get(d.id)
        if t and t.off_platform:
            row = out.setdefault(d.on.year, blank(d.on.year))
            row["sales"] += 1
            row["proceeds_ngn"] += d.gross_ngn
            row["gain_ngn"] += d.gain_ngn
    for t in txs.values():
        if t.off_platform and t.kind == "buy":
            row = out.setdefault(t.occurred_on.year, blank(t.occurred_on.year))
            row["purchases"] += 1
            row["paid_ngn"] += t.fiat_amount or Decimal(0)
    return [out[y] for y in sorted(out)]


# ── balance proof ──
def balance_proofs(ws):
    rows = []
    for acct in ws.accounts.filter(kind=Account.Kind.BANK, archived=False).order_by("name"):
        st = acct.statements.order_by("-as_of").first()
        if st is None or acct.opening_as_of is None:
            rows.append({"account": acct.pk, "name": acct.name, "state": "no_statement"})
            continue
        mv = acct.transactions.filter(kind__in=["bank_in", "bank_out"], occurred_on__gte=acct.opening_as_of, occurred_on__lte=st.as_of)
        br = getattr(acct, "break_reason", None)
        pr = prove(acct.opening_balance, [m.fiat_amount for m in mv], st.closing, br.difference if br else None)
        sig = proof_signature(pr)
        at = getattr(acct, "attestation", None)
        rows.append({"account": acct.pk, "name": acct.name, "as_of": st.as_of, "opening_as_of": acct.opening_as_of,
                     "proof": pr, "signature": sig, "reason": br,
                     "attested": "none" if at is None else "attested" if at.signature == sig else "stale",
                     "attested_by": at.by.get_username() if at else None})
    return rows


def set_statement(ws, user, account, as_of, closing):
    ensure_unlocked(ws)
    old = BalanceStatement.objects.filter(account=account, as_of=as_of).first()
    BalanceStatement.objects.update_or_create(account=account, as_of=as_of, defaults={"workspace": ws, "closing": closing})
    audit.append(ws, user, "Changed the %s statement balance" % account.name,
                 {"as_of": as_of, "from": old.closing if old else None, "to": closing})


def record_break_reason(ws, user, account, reason, note):
    ensure_unlocked(ws)
    row = next((r for r in balance_proofs(ws) if r["account"] == account.pk), None)
    if not row or row.get("state") == "no_statement":
        raise Refused("Add a statement balance first.", "no_statement")
    diff = row["proof"].difference
    if diff == 0:
        raise Refused("This balance already agrees. There is nothing to explain.", "no_difference")
    if not reason.strip():
        raise Refused("Choose a reason.", "reason_required")
    BreakReason.objects.update_or_create(account=account, defaults={"workspace": ws, "difference": diff, "reason": reason[:120], "note": note[:200], "by": user})
    audit.append(ws, user, "Recorded a reason for the %s balance difference" % account.name, {"difference": diff, "reason": reason})


def attest(ws, user, role, accounts):
    if role != "accountant":
        raise Refused("Only the accountant can attest a balance.", "role")
    ensure_unlocked(ws)
    rows = {r["account"]: r for r in balance_proofs(ws)}
    done = []
    with transaction.atomic():
        for acct in accounts:
            r = rows.get(acct.pk)
            if not r or r.get("state") == "no_statement":
                raise Refused("%s has no statement balance yet." % acct.name, "no_statement")
            if r["proof"].state == "differs":
                raise Refused("%s differs from its statement and has no recorded reason." % acct.name, "differs")
            Attestation.objects.update_or_create(account=acct, defaults={"workspace": ws, "signature": r["signature"], "by": user})
            done.append(acct.name)
        audit.append(ws, user, "Attested balances: " + ", ".join(done), {"accounts": done})
    return done


# ── review queue ──
def review_items(ws):
    items = []
    txs = list(ws.transactions.select_related("account"))
    matched_sales = set(Match.objects.filter(workspace=ws).values_list("sale_id", flat=True))
    resolved = set(Resolution.objects.filter(workspace=ws).values_list("transaction_id", flat=True))
    for t in txs:
        if t.kind == "p2p_sale" and t.pk not in matched_sales and t.pk not in resolved:
            items.append({"id": "sale:%d" % t.pk, "type": "sale", "severity": "BLOCK", "tx": t.pk, "stake": t.fiat_amount, "when": t.occurred_on,
                          "title": "Crypto sale with no bank credit", "description": t.description})
        if t.kind == "bank_out" and not t.label and t.pk not in resolved:
            items.append({"id": "debit:%d" % t.pk, "type": "debit", "severity": "WARN", "tx": t.pk, "stake": abs(t.fiat_amount), "when": t.occurred_on,
                          "title": "Bank debit with no category", "description": t.description})
    run = run_engine(ws)
    for p in run["problems"]:
        t = next((x for x in txs if x.pk == p["tx"]), None)
        reward = bool(t and t.kind == "reward")
        gift = bool(t and t.kind == "gift_in")
        items.append({"id": "detail:%d" % p["tx"], "type": "detail", "severity": "BLOCK", "tx": p["tx"], "stake": None,
                      "when": t.occurred_on if t else None,
                      "title": "Reward needs its value" if reward else "Gift needs its cost" if gift else "Transaction needs more detail",
                      "description": p["problem"], "action": "reward_value" if reward else None})
    for d in run["missing_rates"]:
        stake = sum((abs(t.fiat_amount or t.usd_amount or Decimal(0)) for t in txs if t.occurred_on == d and t.kind in ("buy", "sale", "p2p_sale", "swap", "reward")), Decimal(0))
        items.append({"id": "rate:%s" % d.isoformat(), "type": "rate", "severity": "BLOCK", "tx": None, "stake": stake, "when": d,
                      "title": "No NAFEM rate for this date", "description": d.isoformat()})
    comp = run["computation"]
    if comp:
        for d in comp.disposals:
            if d.shortfall_units > 0:
                items.append({"id": "basis:%s" % d.id, "type": "basis", "severity": "BLOCK", "tx": int(d.id[2:]), "stake": to_kobo(d.gross_ngn * d.shortfall_units / d.units), "when": d.on,
                              "title": "Sale with no purchase on record", "description": "%s units were sold with no purchase on record." % format(d.shortfall_units.normalize(), "f")})
    if comp:
        off = {t.tag for t in txs if t.off_platform}
        creator = {t.tag for t in txs if t.category == 5 and t.nft_role == "creator"}
        have = set(WhtReceipt.objects.filter(workspace=ws).values_list("transaction_id", flat=True))
        for d in comp.disposals:
            if d.gift or d.id in off or d.id in creator or int(d.id[2:]) in have:
                continue
            due = disposal_wht(d)
            if due > 0:
                items.append({"id": "wht:%s" % d.id, "type": "wht", "severity": "WARN", "tx": int(d.id[2:]), "stake": due, "when": d.on,
                              "title": "Withholding with no receipt",
                              "description": "Add the platform's receipt for the 1%% withheld, so it can be credited (WHT Regulations 2024 reg. 8)."})
    for r in balance_proofs(ws):
        if r.get("state") != "no_statement" and r["proof"].state == "differs":
            items.append({"id": "balance:%d" % r["account"], "type": "balance", "severity": "WARN", "tx": None, "stake": abs(r["proof"].difference),
                          "when": r["as_of"], "title": "%s balance differs from the statement" % r["name"], "description": ""})
    if ws.rules_reviewed_by_id is None:
        items.append({"id": "rules", "type": "rules", "severity": "WARN", "tx": None, "stake": None, "when": None,
                      "title": "Tax rules not confirmed by a tax professional", "description": ""})
    items.sort(key=lambda i: (i["stake"] is not None, i["stake"] or Decimal(0)), reverse=True)
    return items


def total_stake(items):
    """Each transaction is counted once, even when it carries two flags (the batch bar's total)."""
    seen = {}
    for i in items:
        if i["stake"]:
            key = ("tx", i["tx"]) if i["tx"] else ("id", i["id"])
            seen[key] = max(seen.get(key, Decimal(0)), i["stake"])
    return sum(seen.values(), Decimal(0))


# ── actions on the queue ──
def link(ws, user, sale, credit, accept_difference=False):
    ensure_unlocked(ws)
    if sale.workspace_id != ws.pk or credit.workspace_id != ws.pk:
        raise Refused("Both rows must belong to this workspace.", "scope")
    if sale.kind != "p2p_sale" or credit.kind != "bank_in":
        raise Refused("Link a peer-to-peer sale to a bank credit.", "kind")
    diff = credit.fiat_amount - sale.fiat_amount
    if diff != 0 and not accept_difference:
        raise Refused("The amounts differ by %s. Confirm the difference to link them." % abs(diff), "difference")
    if Match.objects.filter(sale=sale).exists() or Match.objects.filter(credit=credit).exists():
        raise Refused("One of these is already linked.", "already_linked")
    Match.objects.create(workspace=ws, sale=sale, credit=credit, difference=diff, by=user)
    audit.append(ws, user, "Linked %s to a bank credit" % (sale.reference or sale.tag), {"sale": sale.pk, "credit": credit.pk, "difference": diff})


def resolve(ws, user, tx, note):
    ensure_unlocked(ws)
    if tx.workspace_id != ws.pk:
        raise Refused("That row is not in this workspace.", "scope")
    if not note.strip():
        raise Refused("Add a note saying what this was.", "note_required")
    Resolution.objects.update_or_create(transaction=tx, defaults={"workspace": ws, "note": note[:200], "by": user})
    if tx.kind == "bank_out" and not tx.label:
        Transaction.objects.filter(pk=tx.pk).update(label=note[:60])
    audit.append(ws, user, "%s (%s)" % (note, tx.reference or tx.description or tx.tag), {"tx": tx.pk})


def batch_link_exact(ws, user, sale_ids):
    """Link every selected sale that has exactly one clear bank credit of the same amount.
    The rule lives in taxengine.plan_exact_matches. Sales that do not qualify are left alone and reported."""
    ensure_unlocked(ws)
    sales = list(ws.transactions.filter(pk__in=sale_ids, kind="p2p_sale", match_as_sale__isnull=True, resolution__isnull=True))
    credits = list(ws.transactions.filter(kind="bank_in", match_as_credit__isnull=True, resolution__isnull=True))
    plan = plan_exact_matches([Candidate(str(s.pk), s.fiat_amount, s.occurred_on) for s in sales],
                              [Candidate(str(c.pk), c.fiat_amount, c.occurred_on) for c in credits])
    by_id = {t.pk: t for t in sales + credits}
    with transaction.atomic():
        for sid, cid in plan:
            Match.objects.create(workspace=ws, sale=by_id[int(sid)], credit=by_id[int(cid)], difference=Decimal(0), by=user, batch=True)
        if plan:
            audit.append(ws, user, "Batch: linked %d exact match%s" % (len(plan), "" if len(plan) == 1 else "es"),
                         {"pairs": [[int(s), int(c)] for s, c in plan]})
    linked = {int(s) for s, _ in plan}
    return {"linked": len(plan), "left_for_review": [s.pk for s in sales if s.pk not in linked], "unknown_ids": sorted(set(sale_ids) - {s.pk for s in sales})}


def credit_candidates(ws, sale, show_all=False):
    """Unlinked bank credits that could be the payment for this sale, best first.
    By default only credits the scoring accepts (close in amount and in time); show_all lists the nearest credits by date."""
    if sale.workspace_id != ws.pk or sale.kind != "p2p_sale":
        raise Refused("Pick a peer-to-peer sale from this workspace.", "kind")
    rows = []
    for c in ws.transactions.filter(kind="bank_in", match_as_credit__isnull=True, resolution__isnull=True).select_related("account"):
        score, diff, days = score_candidate(sale.fiat_amount, sale.occurred_on, Candidate(str(c.pk), c.fiat_amount, c.occurred_on))
        if score > 0 or show_all:
            rows.append({"id": c.pk, "on": c.occurred_on, "amount": c.fiat_amount, "difference": diff, "days": days, "score": score.quantize(Decimal("0.01")),
                         "account": c.account.name, "description": c.description, "reference": c.reference})
    rows.sort(key=lambda r: (r["difference"] != 0, -r["score"], abs(r["days"])) if not show_all else (abs(r["days"]), abs(r["difference"])))
    return to_json(rows[:30])


# ── accountant invitations ──
def _sec():
    from . import security  # security imports this module, so it is loaded when needed
    return security


INVITE_DAYS = 14
MAX_PENDING_INVITES = 20


def _app_link():
    base = getattr(settings, "APP_URL", "")
    return "\n\nOpen Cee Ledger: %s\n" % base if base else "\n"


def invite_accountant(ws, user, raw_email, access_ends):
    """Owner offers accountant access to an email address. Nothing about whether the address has an account is revealed."""
    email = _sec().normalise_email(raw_email)
    if email == (user.email or "").lower():
        raise Refused("That is your own email address.", "invalid")
    held = Membership.objects.filter(workspace=ws, role="accountant", revoked=False, user__email__iexact=email).exclude(access_ends__lt=timezone.localdate()).exists()
    if held:
        raise Refused("That person already has access.", "invalid")
    if cache.get("invites:%d" % user.pk, 0) >= 20:
        raise Refused("Too many invitations sent in the last hour. Try again later.", "too_many")
    if Invitation.objects.filter(workspace=ws, status="pending").exclude(email=email).count() >= MAX_PENDING_INVITES:
        raise Refused("There are already %d invitations waiting. Cancel some before sending more." % MAX_PENDING_INVITES, "too_many")
    with transaction.atomic():
        Invitation.objects.filter(workspace=ws, email=email, status="pending").update(status="cancelled", decided_at=timezone.now())  # a new offer replaces the old one
        inv = Invitation.objects.create(workspace=ws, email=email, invited_by=user, access_ends=access_ends, expires_at=timezone.now() + timedelta(days=INVITE_DAYS))
        audit.append(ws, user, "Invited an accountant (%s)" % _sec().mask_email(email), {"invitation": inv.pk, "access_ends": access_ends})
    cache.set("invites:%d" % user.pk, cache.get("invites:%d" % user.pk, 0) + 1, 3600)
    send_mail("You have been invited to a Cee Ledger workspace",
              "%s has invited you to review their books on Cee Ledger as an accountant.\n\n"
              "Sign in with the account that uses this email address, and the invitation appears on the first screen. You choose whether to accept. "
              "Accountants sign in with two-factor authentication, so you will be asked to set that up.\n\n"
              "If you were not expecting this, ignore this message: nothing happens unless you accept. The invitation ends after %d days.%s"
              % (user.get_username(), INVITE_DAYS, _app_link()), None, [email], fail_silently=True)
    return inv


def pending_invitations(user):
    """Invitations this person can act on: sent to their verified email address, not expired, not yet answered."""
    if not user.email or not _sec().email_verified(user):
        return []
    return list(Invitation.objects.filter(email=user.email.lower(), status="pending", expires_at__gt=timezone.now()).select_related("workspace", "invited_by").order_by("-created_at"))


def _mine(user, inv_id):
    inv = next((i for i in pending_invitations(user) if i.pk == inv_id), None)
    if inv is None:
        raise Refused("That invitation is no longer open.", "gone")
    return inv


def accept_invitation(user, inv_id):
    inv = _mine(user, inv_id)
    ws = inv.workspace
    if inv.access_ends and inv.access_ends < timezone.localdate():
        raise Refused("The access period in this invitation has already ended. Ask the owner for a new one.", "gone")
    m = Membership.objects.filter(workspace=ws, user=user).first()
    if m and m.role == "owner":
        raise Refused("You already own this workspace.", "invalid")
    with transaction.atomic():
        if m:
            m.revoked, m.access_ends, m.role = False, inv.access_ends, "accountant"
            m.save()
        else:
            Membership.objects.create(workspace=ws, user=user, role="accountant", access_ends=inv.access_ends)
        inv.status, inv.decided_at = "accepted", timezone.now()
        inv.save(update_fields=["status", "decided_at"])
        audit.append(ws, user, "%s accepted accountant access" % user.get_username(), {"invitation": inv.pk, "access_ends": inv.access_ends})
    return ws


def decline_invitation(user, inv_id):
    inv = _mine(user, inv_id)
    inv.status, inv.decided_at = "declined", timezone.now()
    inv.save(update_fields=["status", "decided_at"])
    audit.append(inv.workspace, user, "%s declined accountant access" % user.get_username(), {"invitation": inv.pk})


def cancel_invitation(ws, user, inv_id):
    inv = Invitation.objects.filter(workspace=ws, pk=inv_id, status="pending").first()
    if inv is None:
        raise Refused("That invitation is no longer open.", "gone")
    inv.status, inv.decided_at = "cancelled", timezone.now()
    inv.save(update_fields=["status", "decided_at"])
    audit.append(ws, user, "Cancelled an invitation (%s)" % _sec().mask_email(inv.email), {"invitation": inv.pk})


# ── bank statement import ──
PREVIEW_ROWS = 300


def _statement_ref(account, row, n):
    text = re.sub(r"\s+", " ", row.description).strip().lower()
    return hashlib.sha256(("%s|%s|%s|%s|%s|%d" % (account.pk, row.on, row.amount, row.reference.strip().lower(), text, n)).encode()).hexdigest()[:32]


def import_statement(ws, user, account, parsed, commit=False, include_possible=False):
    """Preview or save the rows of a parsed statement as bank rows in one account.

    A row seen before (same account, date, amount, reference and narration; the nth identical row is its own row)
    is skipped, so loading an overlapping statement twice adds nothing. A row that matches one typed in by hand
    (same account, date and amount) is held back as 'possible' unless the person says to include it."""
    if account.workspace_id != ws.pk or account.kind != Account.Kind.BANK or account.archived:
        raise Refused("Choose one of your naira bank or wallet accounts.", "scope")
    if commit:
        ensure_unlocked(ws)
    seen, rows = {}, []
    for r in parsed.rows:
        key = (r.on, r.amount, r.reference.strip().lower(), re.sub(r"\s+", " ", r.description).strip().lower())
        seen[key] = seen.get(key, 0) + 1
        rows.append((r, _statement_ref(account, r, seen[key])))
    known = set(ws.transactions.filter(source="statement", source_ref__in=[ref for _, ref in rows]).values_list("source_ref", flat=True))
    by_hand = set(ws.transactions.filter(account=account, source="").values_list("occurred_on", "fiat_amount"))
    out, to_add = [], []
    for r, ref in rows:
        if r.amount == 0:
            status = "empty"
        elif ref in known:
            status = "duplicate"
        elif (r.on, r.amount) in by_hand:
            status = "possible"
        else:
            status = "new"
        if status == "new" or (status == "possible" and include_possible):
            to_add.append((r, ref))
        out.append({"line": r.line, "on": r.on, "description": r.description, "reference": r.reference, "amount": r.amount, "status": status,
                    "balance_break": r.line in parsed.balance_breaks})
    counts = {k: sum(1 for o in out if o["status"] == k) for k in ("new", "duplicate", "possible", "empty")}
    result = {"kind": parsed.kind, "rows_total": len(out), "rows": out[:PREVIEW_ROWS], "counts": counts, "warnings": parsed.warnings, "skipped_lines": parsed.skipped,
              "opening": parsed.opening, "closing": parsed.closing, "balance_breaks": parsed.balance_breaks,
              "first": min((r.on for r, _ in rows), default=None), "last": max((r.on for r, _ in rows), default=None),
              "money_in": sum((r.amount for r, _ in rows if r.amount > 0), Decimal(0)), "money_out": sum((-r.amount for r, _ in rows if r.amount < 0), Decimal(0)),
              "committed": False, "added": 0}
    if commit and to_add:
        with transaction.atomic():
            Transaction.objects.bulk_create([
                Transaction(workspace=ws, account=account, occurred_on=r.on, kind="bank_in" if r.amount > 0 else "bank_out", description=r.description[:200],
                            reference=r.reference[:80], fiat_amount=r.amount, source="statement", source_ref=ref) for r, ref in to_add])
            audit.append(ws, user, "Imported %d bank row%s into %s from a %s statement" % (len(to_add), "" if len(to_add) == 1 else "s", account.name, parsed.kind.upper()),
                         {"account": account.pk, "added": len(to_add), "duplicates": counts["duplicate"], "held_back": 0 if include_possible else counts["possible"],
                          "first": result["first"], "last": result["last"]})
    result["committed"] = bool(commit)
    result["added"] = len(to_add) if commit else 0
    return to_json(result)


# ── what was this debit for? ──
def _debit_suggestions(ws):
    debits = list(ws.transactions.filter(kind="bank_out", label="", resolution__isnull=True))
    if not debits:
        return debits, {}
    taken = [(t.fiat_amount, t.occurred_on) for t in ws.transactions.filter(kind="bank_out", label=LABEL_BUY)]
    buys = []
    for t in ws.transactions.filter(kind="buy", fiat_amount__gt=0):
        hit = next((x for x in taken if x[0] == -t.fiat_amount and abs((x[1] - t.occurred_on).days) <= 3), None)
        if hit:
            taken.remove(hit)  # a purchase already explains one debit
        else:
            buys.append(Money(str(t.pk), t.fiat_amount, t.occurred_on))
    credits = [Money(str(t.pk), t.fiat_amount, t.occurred_on, str(t.account_id)) for t in ws.transactions.filter(kind="bank_in")]
    ds = [Money(str(t.pk), t.fiat_amount, t.occurred_on, str(t.account_id), t.description) for t in debits]
    return debits, suggest_debit_labels(ds, buys, credits)


def debit_suggestions(ws):
    debits, found = _debit_suggestions(ws)
    return to_json([{"id": t.pk, "on": t.occurred_on, "amount": -t.fiat_amount, "description": t.description, "label": found[str(t.pk)][0], "reason": found[str(t.pk)][1]}
                    for t in debits if str(t.pk) in found])


def apply_debit_suggestions(ws, user, ids):
    ensure_unlocked(ws)
    _, found = _debit_suggestions(ws)
    todo = [i for i in dict.fromkeys(ids) if str(i) in found]
    with transaction.atomic():
        for i in todo:
            Transaction.objects.filter(pk=i, workspace=ws, label="").update(label=found[str(i)][0])
        if todo:
            audit.append(ws, user, "Applied suggested categories to %d bank debit%s" % (len(todo), "" if len(todo) == 1 else "s"),
                         {"labels": {str(i): found[str(i)][0] for i in todo}})
    return {"applied": len(todo), "skipped": [i for i in ids if i not in todo]}


# ── fingerprint and sign-off ──
def current_fingerprint(ws):
    run = run_engine(ws)
    comp = run["computation"]
    snap = {
        "rules": RULEPACK,
        "settings": [ws.method, ws.deduct_fees, ws.carry_back_days, ws.first_dollar_year, ws.other_income_ngn],
        # own_rate joins a row only when it is set, so books approved before the field existed keep their fingerprint
        # the same goes for the off-platform and no-market-value marks, which join only when set
        "rows": [[t.pk, t.kind, t.occurred_on, t.fiat_amount, t.units, t.usd_amount, t.label] + ([t.own_rate] if t.own_rate is not None else [])
                 + (["off_platform"] if t.off_platform else []) + (["no_market_value"] if t.no_market_value else [])
                 + (["connected", t.market_usd] if t.connected_person else []) + (["nft", t.nft_role] if t.nft_role else [])
                 for t in ws.transactions.all()],
        "wht_receipts": sorted([r.transaction_id, r.receipt_number, r.amount_ngn] for r in WhtReceipt.objects.filter(workspace=ws)),
        "matches": sorted([m.sale_id, m.credit_id, m.difference] for m in ws.matches.all()),
        "resolutions": sorted([r.transaction_id, r.note] for r in ws.resolutions.all()),
        "rates": sorted([r.on, r.naira_per_usd, r.is_substitute] for r in NafemRate.objects.all()),
        "gain": comp.net_gain_ngn if comp else None,
        "balances": [[r["account"], r["proof"].expected, r["proof"].statement, r["proof"].state] if r.get("proof") else [r["account"], None] for r in balance_proofs(ws)],
    }
    return fingerprint(snap)


def _signoff(ws):
    so, _ = SignOff.objects.get_or_create(workspace=ws)
    return so


def prepare(ws, user, role):
    if role != "owner":
        raise Refused("The account owner prepares the pack.", "role")
    so = _signoff(ws)
    if so.locked:
        raise Refused("Already approved and locked. Reopen it first.", "locked")
    blockers = [i for i in review_items(ws) if i["severity"] == "BLOCK"]
    if blockers:
        raise Refused("%d blocking item%s to clear first." % (len(blockers), "" if len(blockers) == 1 else "s"), "blocked")
    with transaction.atomic():
        if ws.method_locked_at is None:
            Workspace.objects.filter(pk=ws.pk).update(method_locked_at=timezone.now())  # para 9.3.3(3): no switching afterwards
        fp = current_fingerprint(ws)
        so.prepared_by, so.prepared_at, so.prepared_fp = user, timezone.now(), fp
        so.approved_by, so.approved_at, so.approved_fp, so.locked = None, None, "", False
        so.save()
        audit.append(ws, user, "Prepared the filing pack", {"fingerprint": fp[:12]})
    return fp


def approve(ws, user, role):
    if role != "accountant":
        raise Refused("Only the accountant can approve.", "role")
    so = _signoff(ws)
    if so.prepared_by_id is None:
        raise Refused("Nothing has been prepared yet.", "not_prepared")
    if so.prepared_by_id == user.pk:
        raise Refused("You prepared this pack, so someone else must approve it.", "same_person")
    if ws.rules_reviewed_by_id is None:
        raise Refused("Confirm the tax rules first.", "rules")
    fp = current_fingerprint(ws)
    if fp != so.prepared_fp:
        raise Refused("The books changed after the pack was prepared. Prepare it again.", "stale")
    with transaction.atomic():
        so.approved_by, so.approved_at, so.approved_fp, so.locked = user, timezone.now(), fp, True
        so.save()
        audit.append(ws, user, "Approved the filing pack and locked the books", {"fingerprint": fp[:12]})


def reopen(ws, user, role, reason):
    if role != "accountant":
        raise Refused("Only the accountant can reopen an approved pack. Ask them to, and give your reason.", "role")
    so = _signoff(ws)
    if not so.locked and so.approved_by_id is None:
        raise Refused("The sign-off is not approved, so there is nothing to reopen.", "not_approved")
    if len((reason or "").strip()) < MIN_REASON:
        raise Refused("Give a reason of at least %d characters." % MIN_REASON, "reason_required")
    with transaction.atomic():
        so.approved_by, so.approved_at, so.approved_fp, so.locked = None, None, "", False
        so.save()
        audit.append(ws, user, "Reopened the sign-off. Reason: " + reason.strip(), {})


def request_reopen(ws, user, role, reason):
    if role != "owner":
        raise Refused("Only the account owner can ask for a reopen.", "role")
    so = _signoff(ws)
    if not so.locked:
        raise Refused("The books are not locked, so there is nothing to reopen.", "not_approved")
    if len((reason or "").strip()) < MIN_REASON:
        raise Refused("Give a reason of at least %d characters." % MIN_REASON, "reason_required")
    audit.append(ws, user, "Asked the accountant to reopen the sign-off. Reason: " + reason.strip(), {})


def confirm_rules(ws, user, role):
    if role != "accountant":
        raise Refused("Only a tax professional can confirm the rules.", "role")
    ensure_unlocked(ws)
    Workspace.objects.filter(pk=ws.pk).update(rules_reviewed_by=user, rules_reviewed_at=timezone.now())
    audit.append(ws, user, "Confirmed the tax rules were reviewed", {"rulepack": RULEPACK})
