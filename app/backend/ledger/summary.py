"""The figures behind the Home screen: money in and out by month, proof of funds, accounts and holdings at cost.

Nothing here is a new tax rule. The tax estimate is the same figure the Gains and tax report shows for the year (so the Home screen
and the report never disagree, a complaint users make about other tools), and holdings come from the same engine run.

Proof of funds: a naira credit counts as explained when a person has linked it to the sale that produced it, given it a category
(label), or recorded what it was in the review queue. The rest is money a bank, an exchange or the tax office could ask about.
"""
from collections import defaultdict
from decimal import Decimal

from . import services
from .models import Account

ZERO = Decimal("0.00")


def _pct(part, whole):
    if not whole:
        return None
    return (Decimal(100) * part / whole).quantize(Decimal("0.1"))


def years_with_rows(ws):
    return sorted({d.year for d in ws.transactions.values_list("occurred_on", flat=True)})


def home_summary(ws, year):
    rows = list(ws.transactions.filter(occurred_on__year=year, kind__in=["bank_in", "bank_out"])
                .select_related("account", "match_as_credit", "resolution"))
    months = {m: {"month": "%04d-%02d" % (year, m), "money_in": ZERO, "money_out": ZERO} for m in range(1, 13)}
    money_in = money_out = explained = ZERO
    by = {"linked_to_sale": ZERO, "categorised": ZERO, "noted_in_review": ZERO}
    credits = explained_n = 0
    sources, spending = defaultdict(lambda: [ZERO, 0]), defaultdict(lambda: [ZERO, 0])
    for t in rows:
        amt = t.fiat_amount or ZERO
        m = months[t.occurred_on.month]
        if t.kind == "bank_in" and amt > 0:
            money_in += amt
            m["money_in"] += amt
            credits += 1
            linked = _has(t, "match_as_credit")
            noted = _has(t, "resolution")
            src = "Crypto sales" if linked else (t.label or ("Noted in review" if noted else "Not explained yet"))
            sources[src][0] += amt
            sources[src][1] += 1
            if linked:
                by["linked_to_sale"] += amt
            elif t.label:
                by["categorised"] += amt
            elif noted:
                by["noted_in_review"] += amt
            if linked or t.label or noted:
                explained += amt
                explained_n += 1
        else:
            out = -amt if amt < 0 else amt
            money_out += out
            m["money_out"] += out
            spending[t.label or "No category yet"][0] += out
            spending[t.label or "No category yet"][1] += 1
    series = [{**m, "net": m["money_in"] - m["money_out"]} for m in months.values()]
    return services.to_json({
        "year": year,
        "years": years_with_rows(ws) or [year],
        "totals": {"money_in": money_in, "money_out": money_out, "net": money_in - money_out, "rows": len(rows)},
        "months": series,
        "proof": {"credits_ngn": money_in, "explained_ngn": explained, "unexplained_ngn": money_in - explained,
                  "credits": credits, "explained": explained_n, "unexplained": credits - explained_n,
                  "percent": _pct(explained, money_in), "by": by,
                  "rule": "A credit counts as explained once it is linked to the sale that produced it, given a category, or noted in the review queue."},
        "money_in_by": _ranked(sources),
        "money_out_by": _ranked(spending),
        "accounts": _accounts(ws),
        **_engine_figures(ws, year),
    })


def _ranked(groups, top=5):
    """Largest first; past the top five, the rest fold into one "Everything else" row so a chart never needs more than six bars."""
    items = sorted(groups.items(), key=lambda kv: (-kv[1][0], kv[0]))
    rows = [{"name": k, "amount_ngn": v[0], "count": v[1]} for k, v in items[:top]]
    rest = items[top:]
    if rest:
        rows.append({"name": "Everything else", "amount_ngn": sum((v[0] for _, v in rest), ZERO), "count": sum(v[1] for _, v in rest)})
    return rows


def _has(t, rel):
    try:
        return getattr(t, rel) is not None
    except Exception:  # a reverse one-to-one with no row raises DoesNotExist
        return False


def _accounts(ws):
    proofs = {r["account"]: r for r in services.balance_proofs(ws)}
    out = []
    for a in ws.accounts.filter(archived=False).order_by("kind", "name"):
        row = {"id": a.pk, "name": a.name, "kind": a.kind, "platform": a.platform, "balance_ngn": None, "as_of": None, "state": None}
        if a.kind == Account.Kind.BANK:
            moves = a.transactions.filter(kind__in=["bank_in", "bank_out"])
            if a.opening_as_of:
                moves = moves.filter(occurred_on__gte=a.opening_as_of)
            last = moves.order_by("-occurred_on").values_list("occurred_on", flat=True).first()
            row["balance_ngn"] = a.opening_balance + sum((t.fiat_amount or ZERO for t in moves), ZERO)
            row["as_of"] = last or a.opening_as_of
            p = proofs.get(a.pk)
            row["state"] = "no_statement" if not p or p.get("state") == "no_statement" else p["proof"].state
        out.append(row)
    return out


def _engine_figures(ws, year):
    """Holdings at cost and the year's tax estimate, both from the same engine run as the Gains and tax report."""
    run = services.run_engine(ws)
    comp = run["computation"]
    holdings = None
    if comp is not None:
        by_asset = defaultdict(lambda: [Decimal(0), Decimal(0)])
        for lot in comp.lots:
            if lot.remaining > 0:
                by_asset[lot.asset][0] += lot.remaining
                by_asset[lot.asset][1] += lot.cost_remaining
        holdings = [{"asset": k, "units": v[0].normalize(), "cost_usd": v[1].quantize(Decimal("0.01"))} for k, v in sorted(by_asset.items())]
    tax = {"estimate_ngn": None, "status": "none"}
    if ws.taxpayer_type == "company":
        tax["status"] = "company"
    elif run["blocked"]:
        tax["status"] = "blocked"
    else:
        g = services.gains_report(ws)
        row = next((y for y in g.get("years", []) if y["year"] == year), None)
        if row and row.get("tax_with_gain_ngn") is not None:
            tax = {"estimate_ngn": row["tax_with_gain_ngn"], "extra_from_gains_ngn": row.get("extra_tax_ngn"), "status": "draft"}
    # The estimate taxes crypto gains on top of the other income the owner typed in Settings. Bank credits are not read as income,
    # so the screen must say which income it used.
    tax["other_income_ngn"] = services.to_json({"v": ws.other_income_ngn})["v"]
    return {"holdings": holdings, "holdings_note": "At cost in US dollars, from your records. Cee Ledger has no live prices, so this is not today's market value.",
            "tax": tax}

