from datetime import date
from decimal import Decimal as D

import pytest

from taxengine import (
    Candidate, Disposal, RateTable, apply_loss_carry_forward, compute, expected_disposal_wht, fingerprint,
    chain_hash, verify_chain, net_by_year, net_units_after_stamp_duty, plan_exact_matches, prove, proof_signature,
    reconcile_wht, received_with_fmv, score_candidate, tax_on, canonical_json, GENESIS,
)


def test_year_netting_and_loss_carry_forward():
    rates = RateTable({date(2026, 3, 1): "1000", date(2027, 3, 1): "1000", date(2028, 3, 1): "1000"})
    acqs = [received_with_fmv("a", "BTC", date(2025, 1, 1), "3", "3000")]  # $1,000 each
    disps = [
        Disposal("d26", "BTC", date(2026, 3, 1), "1", proceeds_usd="400"),   # loss 600 USD
        Disposal("d27", "BTC", date(2027, 3, 1), "1", proceeds_usd="1500"),  # gain 500 USD
        Disposal("d28", "BTC", date(2028, 3, 1), "1", proceeds_usd="2000"),  # gain 1000 USD
    ]
    out = compute(acqs, disps, rates)
    nets = net_by_year(out.disposals)
    assert nets[2026].net_ngn == D("-600000.00")
    tax = {t.year: t for t in apply_loss_carry_forward(nets)}
    assert tax[2026].taxable_gain_ngn == 0 and tax[2026].loss_carried_ngn == D("600000.00")
    assert tax[2027].loss_used_ngn == D("500000.00") and tax[2027].taxable_gain_ngn == 0
    assert tax[2027].loss_carried_ngn == D("100000.00")
    assert tax[2028].loss_used_ngn == D("100000.00") and tax[2028].taxable_gain_ngn == D("900000.00")
    assert tax[2028].loss_carried_ngn == 0


def test_losses_net_against_gains_inside_one_year():
    rates = RateTable({date(2026, 3, 1): "1000", date(2026, 4, 1): "1000"})
    acqs = [received_with_fmv("a", "BTC", date(2025, 1, 1), "2", "2000")]
    disps = [Disposal("g", "BTC", date(2026, 3, 1), "1", proceeds_usd="1700"), Disposal("l", "BTC", date(2026, 4, 1), "1", proceeds_usd="800")]
    n = net_by_year(compute(acqs, disps, rates).disposals)[2026]
    assert (n.gains_ngn, n.losses_ngn, n.net_ngn, n.disposals) == (D("700000.00"), D("200000.00"), D("500000.00"), 2)


def test_opening_loss_is_applied_and_negative_opening_refused():
    nets = {2026: type("N", (), {"net_ngn": D("300")})()}
    assert apply_loss_carry_forward(nets, 1000)[0].loss_carried_ngn == D("700")
    with pytest.raises(ValueError):
        apply_loss_carry_forward(nets, -1)


@pytest.mark.parametrize("income,expected", [
    ("0", "0.00"), ("800000", "0.00"), ("3000000", "330000.00"), ("12000000", "1950000.00"),
    ("25000000", "4680000.00"), ("50000000", "10430000.00"), ("60000000", "12930000.00"),
])
def test_bands_at_each_boundary(income, expected):
    assert tax_on(income).tax == D(expected)


def test_bands_match_prototype_sample():
    # prototype: other income N2,400,000 plus gain N1,191,504 -> tax on N3,591,504
    t = tax_on("3591504").tax
    assert t == D("330000.00") + (D("3591504") - D("3000000")) * D("0.18")  # 330,000 + 106,470.72
    assert t == D("436470.72")


def test_withholding_applies_to_categories_1_3_5_only():
    rates = RateTable({date(2026, 5, 1): "1000"})
    acqs = [received_with_fmv("b", "BTC", date(2026, 1, 1), "1", "100"), received_with_fmv("u", "USDT", date(2026, 1, 1), "100", "100")]
    disps = [Disposal("btc", "BTC", date(2026, 5, 1), "1", proceeds_ngn="200000", category=1),
             Disposal("usdt", "USDT", date(2026, 5, 1), "100", proceeds_ngn="150000", category=2)]
    out = compute(acqs, disps, rates)
    assert expected_disposal_wht(out.disposals) == D("2000.00")  # 1% of 200,000 only
    assert reconcile_wht("2000", "1500")["state"] == "platform_withheld_less"
    assert reconcile_wht("2000", "2000")["state"] == "agrees"
    assert reconcile_wht("2000", "2500")["state"] == "platform_withheld_more"


def test_stamp_duty_reduces_units_received():
    assert net_units_after_stamp_duty("100") == D("98.5")


def test_matching_scores_and_strict_batch_plan():
    sales = [Candidate("BY-3310", "546000", date(2026, 11, 8)), Candidate("BY-3287", "272250", date(2026, 11, 3)),
             Candidate("B41092", "398640", date(2026, 11, 1)), Candidate("B40990", "329220", date(2026, 10, 29))]
    credits = [Candidate("t06", "546000", date(2026, 11, 8)), Candidate("t13", "272250", date(2026, 11, 3)),
               Candidate("t16", "399000", date(2026, 11, 1))]
    plan = dict(plan_exact_matches(sales, credits))
    assert plan == {"BY-3310": "t06", "BY-3287": "t13"}  # B41092 differs by N360; B40990 has no credit
    score, diff, days = score_candidate("398640", date(2026, 11, 1), credits[2])
    assert diff == D("360") and days == 0 and score == D("0.7") * D("0.97") + D("0.3")


def test_two_day_gap_is_not_strong_even_when_exact():
    s = [Candidate("s", "1000", date(2026, 1, 1))]
    assert plan_exact_matches(s, [Candidate("c", "1000", date(2026, 1, 2))]) == [("s", "c")]
    assert plan_exact_matches(s, [Candidate("c", "1000", date(2026, 1, 3))]) == []  # 0.88 < 0.95
    assert plan_exact_matches(s, [Candidate("c", "1000", date(2025, 12, 31))]) == []  # credit before sale


def test_batch_plan_never_reuses_a_credit_or_picks_between_twins():
    s = [Candidate("a", "1000", date(2026, 1, 1)), Candidate("b", "1000", date(2026, 1, 1))]
    one = [Candidate("c", "1000", date(2026, 1, 1))]
    assert len(plan_exact_matches(s, one)) == 1  # the credit is used once
    two = [Candidate("c1", "1000", date(2026, 1, 1)), Candidate("c2", "1000", date(2026, 1, 1))]
    assert plan_exact_matches(s, two) == []  # indistinguishable credits: a person decides


def test_balance_proof_states_and_signature():
    p = prove("470000", ["15000", "272250", "-15000"], "875892")
    assert p.money_in == D("287250") and p.money_out == D("15000") and p.expected == D("742250")
    p = prove("470000", ["-15000", "272250", "150000"], "875892")
    assert p.expected == D("877250") and p.difference == D("-1358") and p.state == "differs"
    assert prove("470000", ["-15000", "272250", "150000"], "875892", explained_difference="-1358").state == "explained"
    assert prove("470000", ["-15000", "272250", "150000"], "875892", explained_difference="-1000").state == "differs"
    assert prove("470000", ["-15000", "272250", "150000"], "877250").state == "agrees"
    a = proof_signature(prove("1", ["2"], "3"))
    assert a == proof_signature(prove("1", ["2"], "3"))
    assert a != proof_signature(prove("1", ["2", "0.01"], "3"))  # a new movement changes it
    assert a != proof_signature(prove("1", ["2"], "3.01"))  # a new statement balance changes it


def test_canonical_json_is_stable_and_strict():
    assert canonical_json({"b": D("1.50"), "a": date(2026, 1, 2)}) == '{"a":"2026-01-02","b":"1.50"}'
    assert fingerprint({"x": 1, "y": 2}) == fingerprint({"y": 2, "x": 1})
    with pytest.raises(TypeError):
        canonical_json({"x": object()})
    with pytest.raises(ValueError):
        canonical_json({"x": float("nan")})


def test_audit_chain_detects_edits_and_reordering():
    entries, prev = [], GENESIS
    for i in range(4):
        e = {"ts": "t%d" % i, "actor": "u", "action": "act%d" % i, "detail": {"n": i}}
        e["entry_hash"] = prev = chain_hash(prev, e["ts"], e["actor"], e["action"], e["detail"])
        entries.append(e)
    assert verify_chain(entries) is None
    edited = [dict(e) for e in entries]; edited[1]["detail"] = {"n": 99}
    assert verify_chain(edited) == 1
    assert verify_chain([entries[1], entries[0], *entries[2:]]) == 0
    assert verify_chain(entries[1:]) == 0  # a deleted first entry breaks the link
