"""Engine tests. The first two reproduce the worked examples in NRS Information Circular 2026/21."""
from datetime import date
from decimal import Decimal as D

import pytest

from taxengine import (
    Acquisition, Disposal, Method, MissingRate, RateTable, compute, purchase, received_with_fmv, dec, to_kobo,
)


def rt(**kw):
    return RateTable({date.fromisoformat(k.replace("_", "-")): v for k, v in kw.items()}, source="test")


def test_illustration_2_dollar_method_beats_naira_only():
    # Buy BTC for N1,000,000 at N1,000/$ (cost $1,000). Sell for N1,970,000 at N1,500/$.
    rates = RateTable({date(2026, 1, 5): "1000", date(2026, 6, 5): "1500"})
    buy = purchase("b1", "BTC", date(2026, 1, 5), "1000000", "0.01", rates)
    assert buy.cost_usd == D("1000")
    out = compute([buy], [Disposal("s1", "BTC", date(2026, 6, 5), "0.01", proceeds_ngn="1970000")], rates)
    r = out.disposals[0]
    assert to_kobo(r.proceeds_usd) == D("1313.33")  # shown to cents in the circular
    assert to_kobo(r.gain_usd) == D("313.33")
    assert r.gain_ngn == D("470000.00")  # not N970,000 as a naira-only calculation would say
    assert out.complete


def test_illustration_3_swap_uses_fair_market_value_and_sets_new_cost_base():
    rates = RateTable({date(2026, 3, 1): "1600"})
    eth = received_with_fmv("eth-lot", "ETH", date(2026, 1, 2), "2", "3000", origin="purchase")
    swap = Disposal("sw1", "ETH", date(2026, 3, 1), "2", proceeds_usd="4000")
    out = compute([eth], [swap], rates)
    assert out.disposals[0].gain_usd == D("1000")
    assert out.disposals[0].gain_ngn == D("1600000.00")
    btc = received_with_fmv("btc-lot", "BTC", date(2026, 3, 1), "0.05", "4000", origin="swap")
    assert btc.cost_usd == D("4000")  # the received asset starts at the value given up


def sample_btc(rates=None):
    """The prototype's BTC sample, in USD cents converted to dollars: the engine and the UI must agree."""
    rates = rates or RateTable({date(2026, 11, 18): "1838", date(2026, 12, 2): "1842"})
    acqs = [
        received_with_fmv("t19", "BTC", date(2026, 9, 3), "0.05", "3000", "purchase"),
        received_with_fmv("t20", "BTC", date(2026, 10, 14), "0.03", "1980", "purchase"),
    ]
    disps = [
        Disposal("t21", "BTC", date(2026, 11, 18), "0.06", proceeds_usd="4200", fee_usd="12"),
        Disposal("t22", "BTC", date(2026, 12, 2), "0.02", proceeds_usd="1440"),
    ]
    return acqs, disps, rates


def test_matches_the_prototype_figures_when_fees_are_deducted():
    acqs, disps, rates = sample_btc()
    out = compute(acqs, disps, rates, deduct_fees=True)
    a, b = out.disposals
    assert a.cost_usd == D("3660")  # 0.05 BTC from lot 19 + 0.01 BTC of lot 20 (1980 x 1/3 = 660)
    assert a.gain_ngn == D("970464.00")
    assert b.gain_ngn == D("221040.00")
    assert out.net_gain_ngn == D("1191504.00")
    assert [u.lot_id for u in a.uses] == ["t19", "t20"]
    assert all(l.remaining == 0 for l in out.lots)


def test_fees_are_not_deducted_unless_asked():
    acqs, disps, rates = sample_btc()
    off = compute(acqs, disps, rates).net_gain_ngn
    on = compute(acqs, disps, rates, deduct_fees=True).net_gain_ngn
    assert off - on == D("12") * D("1838")  # the $12 fee at the sale-date rate


def test_a_sale_cannot_use_units_bought_after_it():
    rates = RateTable({date(2026, 5, 1): "1500"})
    later = received_with_fmv("late", "BTC", date(2026, 6, 1), "1", "50000")
    out = compute([later], [Disposal("s", "BTC", date(2026, 5, 1), "1", proceeds_usd="60000")], rates)
    r = out.disposals[0]
    assert r.shortfall_units == D("1") and not out.complete
    assert r.uses == ()
    assert r.covered_proceeds_usd == D("0") and r.gain_ngn == D("0.00")  # nothing is invented
    assert out.lots[0].remaining == D("1")


def test_shortfall_leaves_uncovered_proceeds_out_of_the_gain():
    rates = RateTable({date(2026, 7, 1): "1000"})
    a = received_with_fmv("a", "BTC", date(2026, 1, 1), "1", "10000")
    out = compute([a], [Disposal("s", "BTC", date(2026, 7, 1), "2", proceeds_usd="30000")], rates)
    r = out.disposals[0]
    assert r.shortfall_units == D("1")
    assert r.covered_proceeds_usd == D("15000")
    assert r.gain_usd == D("5000")  # 15,000 covered proceeds - 10,000 cost; the other half is flagged, not guessed
    assert r.gain_ngn == D("5000000.00")
    assert r.proceeds_usd == D("30000")


def test_weighted_average_pools_cost():
    rates = RateTable({date(2026, 8, 1): "1000"})
    a1 = received_with_fmv("a1", "ETH", date(2026, 1, 1), "1", "1000")
    a2 = received_with_fmv("a2", "ETH", date(2026, 2, 1), "1", "3000")
    sale = Disposal("s", "ETH", date(2026, 8, 1), "1", proceeds_usd="2500")
    fifo = compute([a1, a2], [sale], rates, Method.FIFO).disposals[0]
    wac = compute([a1, a2], [sale], rates, Method.WAC).disposals[0]
    assert fifo.cost_usd == D("1000") and fifo.gain_usd == D("1500")
    assert wac.cost_usd == D("2000") and wac.gain_usd == D("500")  # (1000+3000)/2 per unit
    assert wac.uses[0].lot_id == "POOL"


def test_wac_second_sale_uses_the_reduced_pool():
    rates = RateTable({date(2026, 8, 1): "1000", date(2026, 9, 1): "1000"})
    a1 = received_with_fmv("a1", "ETH", date(2026, 1, 1), "1", "1000")
    a2 = received_with_fmv("a2", "ETH", date(2026, 2, 1), "1", "3000")
    s1 = Disposal("s1", "ETH", date(2026, 8, 1), "1", proceeds_usd="2500")
    s2 = Disposal("s2", "ETH", date(2026, 9, 1), "1", proceeds_usd="2500")
    out = compute([a1, a2], [s1, s2], rates, Method.WAC)
    assert out.disposals[0].cost_usd + out.disposals[1].cost_usd == D("4000")  # all cost used, none lost
    assert sum(l.remaining for l in out.lots) == 0


def test_missing_rate_raises_unless_carrying_is_allowed_and_flags_it():
    rates = RateTable({date(2026, 11, 27): "1500"})  # a Friday
    acqs = [received_with_fmv("a", "BTC", date(2026, 1, 1), "1", "1000")]
    sat = Disposal("s", "BTC", date(2026, 11, 28), "1", proceeds_usd="2000")
    with pytest.raises(MissingRate):
        compute(acqs, [sat], rates)
    out = compute(acqs, [sat], rates, carry_back_days=3)
    assert out.disposals[0].rate_carried and out.disposals[0].rate_date == date(2026, 11, 27)


def test_floats_are_rejected():
    with pytest.raises(TypeError):
        dec(0.1)
    with pytest.raises(TypeError):
        Acquisition("x", "BTC", date(2026, 1, 1), 0.5, "10")
    with pytest.raises(TypeError):
        RateTable({date(2026, 1, 1): 1500.5})


def test_bad_input_is_refused():
    with pytest.raises(ValueError):
        Disposal("s", "BTC", date(2026, 1, 1), "1")  # neither proceeds
    with pytest.raises(ValueError):
        Disposal("s", "BTC", date(2026, 1, 1), "1", proceeds_ngn="1", proceeds_usd="1")  # both
    with pytest.raises(ValueError):
        Disposal("s", "BTC", date(2026, 1, 1), "0", proceeds_usd="1")
    with pytest.raises(ValueError):
        Disposal("s", "BTC", date(2026, 1, 1), "1", proceeds_usd="1", category=7)
    with pytest.raises(ValueError):
        RateTable({date(2026, 1, 1): "0"})
    a = received_with_fmv("a", "BTC", date(2026, 1, 1), "1", "1")
    with pytest.raises(ValueError):
        compute([a, a], [], RateTable({}))


def test_rate_table_rejects_non_dates():
    with pytest.raises(TypeError):
        RateTable({"2026-01-01": "1500"})


# ── Kinds added after the circular gap review (docs/research/phase6/treg-round2-findings.md) ──
def test_gift_out_uses_up_lots_but_creates_no_gain_and_needs_no_rate():
    rates = RateTable({date(2026, 1, 5): "1000"})  # note: no rate on the gift date
    buy = received_with_fmv("b", "BTC", date(2026, 1, 5), "1", "1000", origin="purchase")
    out = compute([buy], [Disposal("g", "BTC", date(2026, 7, 1), "0.4", mode="gift")], rates)
    r = out.disposals[0]
    assert r.mode == "gift" and r.gain_ngn == 0 and r.gross_ngn == 0
    assert r.cost_usd == D("400") and out.lots[0].remaining == D("0.6")
    from taxengine import net_by_year
    assert net_by_year(out.disposals) == {}  # a gift is not a disposal for the year totals


def test_gift_beyond_holdings_is_a_shortfall_not_a_free_gift():
    rates = RateTable({})
    out = compute([], [Disposal("g", "BTC", date(2026, 7, 1), "1", mode="gift")], rates)
    assert not out.complete and out.shortfall_units == D("1")


def test_convert_moves_cost_to_the_new_token_with_no_gain():
    rates = RateTable({date(2026, 9, 1): "1500"})
    eth = received_with_fmv("e", "ETH", date(2026, 1, 2), "2", "3000", origin="purchase")
    conv = Disposal("c", "ETH", date(2026, 2, 1), "2", mode="convert", carry_asset="WETH", carry_units="2")
    sell = Disposal("s", "WETH", date(2026, 9, 1), "2", proceeds_usd="4000")
    out = compute([eth], [conv, sell], rates)
    c, s = out.disposals
    assert c.gain_ngn == 0 and c.mode == "convert"
    assert s.cost_usd == D("3000") and s.gain_usd == D("1000")  # the original cost, not the value at conversion
    assert out.complete


def test_convert_needs_the_new_token_and_forbids_proceeds():
    with pytest.raises(ValueError):
        Disposal("c", "ETH", date(2026, 2, 1), "1", mode="convert")
    with pytest.raises(ValueError):
        Disposal("c", "ETH", date(2026, 2, 1), "1", mode="gift", proceeds_usd="5")
    with pytest.raises(ValueError):
        Disposal("c", "ETH", date(2026, 2, 1), "1", mode="barter")


def test_spend_is_a_taxable_disposal_at_dollar_value():
    rates = RateTable({date(2026, 6, 5): "1500"})
    buy = received_with_fmv("b", "USDT", date(2026, 1, 5), "100", "100", origin="purchase")
    out = compute([buy], [Disposal("p", "USDT", date(2026, 6, 5), "100", proceeds_usd="120")], rates)
    assert out.disposals[0].gain_usd == D("20") and out.disposals[0].gain_ngn == D("30000.00")
