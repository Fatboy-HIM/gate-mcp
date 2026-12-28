"""Rewards as income when received, and trades made directly with another person.

Rules checked on 22 Dec 2026 against NRS Information Circular 2026/21 (31 July 2026):
  * staking, mining and DeFi rewards are taxable income on the date of receipt, not when sold (paras 6.1.1(2), 9.5(4));
  * the amount is the dollar fair market value that day, converted at the CBN rate for that day (9.6(1)), and the same value
    becomes the coins' cost (9.5(4), 9.6(2));
  * a reward with no active market that day is nil at receipt with a nil cost (9.6(4));
  * a trade with no intermediary of any kind is Category C: no one withholds, the taxpayer self-assesses (8.1, 8.2);
  * crypto losses are set only against crypto gains (9.4, NTA 2025 s.28(3)(b)(iv)).
"""
from datetime import date
from decimal import Decimal as D

from ledger import services
from taxengine import tax_on
from .conftest import mk


def url(ws, path):
    return "/api/workspaces/%d/%s" % (ws.pk, path)


def gains(api, users, ws):
    return api(users[0]).get(url(ws, "gains/")).json()


def year(data, y):
    return next(r for r in data["years"] if r["year"] == y)


def test_reward_is_income_on_the_day_received_at_the_official_rate(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "reward", "2026-06-05", asset="ETH", units=D("0.1"), usd_amount=D("300"), description="ETH staking")
    data = gains(api, users, ws)
    assert not data["blocked"]
    r = data["rewards"][0]
    assert r["rate"] == "1500.0000" and r["rate_date"] == "2026-06-05" and not r["no_market_value"]
    assert D(r["income_ngn"]) == D("450000.00")  # $300 at the official 1,500 on the day received
    y = year(data, 2026)
    assert D(y["reward_income_ngn"]) == D("450000.00")
    assert D(y["net_ngn"]) == 0 and y["disposals"] == 0  # nothing was sold: the income is still there to report
    assert D(y["extra_tax_ngn"]) == tax_on(D("450000.00")).tax - tax_on(D(0)).tax


def test_reward_value_becomes_its_cost_so_only_the_rise_is_a_gain(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "reward", "2026-06-05", asset="ETH", units=D("0.1"), usd_amount=D("300"))
    mk(ws, accounts["bin"], "sale", "2026-11-08", asset="ETH", units=D("0.1"), fiat_amount=D("637000"))
    data = gains(api, users, ws)
    d = data["disposals"][0]
    assert D(d["cost_usd"]) == D("300") and D(d["proceeds_usd"]) == D("350")  # 637,000 / 1,820
    assert D(d["gain_ngn"]) == D("91000.00")  # $50 at 1,820: the $300 already taxed as income is not taxed again
    y = year(data, 2026)
    assert D(y["extra_tax_ngn"]) == tax_on(D("541000.00")).tax - tax_on(D(0)).tax


def test_crypto_losses_do_not_reduce_reward_income(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("600000"))
    mk(ws, accounts["bin"], "sale", "2026-11-08", asset="BTC", units=D("0.01"), fiat_amount=D("546000"))  # $300 back on $400 paid
    mk(ws, accounts["bin"], "reward", "2026-11-08", asset="SOL", units=D("2"), usd_amount=D("100"))
    y = year(gains(api, users, ws), 2026)
    assert D(y["net_ngn"]) < 0 and D(y["taxable_gain_ngn"]) == 0
    assert D(y["loss_carried_ngn"]) == -D(y["net_ngn"])  # the whole loss is carried, none spent on the reward
    assert D(y["reward_income_ngn"]) == D("182000.00")
    assert D(y["extra_tax_ngn"]) == tax_on(D("182000.00")).tax - tax_on(D(0)).tax


def test_reward_with_no_value_blocks_until_valued_or_marked(ws, accounts, rates, users, api):
    t = mk(ws, accounts["bin"], "reward", "2026-06-05", asset="XYZ", units=D("500"))
    data = gains(api, users, ws)
    assert data["blocked"] and data["problems"][0]["tx"] == t.pk
    items = services.review_items(ws)
    detail = [i for i in items if i["type"] == "detail"]
    assert detail and detail[0]["severity"] == "BLOCK" and detail[0]["tx"] == t.pk
    t.no_market_value = True
    t.save()
    data = gains(api, users, ws)
    assert not data["blocked"]
    assert data["rewards"][0]["no_market_value"] and D(data["rewards"][0]["income_ngn"]) == 0
    assert D(year(data, 2026)["reward_income_ngn"]) == 0
    assert not [i for i in services.review_items(ws) if i["type"] == "detail"]


def test_unvalued_reward_has_nil_cost_so_the_whole_sale_is_gain(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "reward", "2026-06-05", asset="XYZ", units=D("500"), no_market_value=True)
    mk(ws, accounts["bin"], "sale", "2026-11-08", asset="XYZ", units=D("500"), fiat_amount=D("182000"))
    d = gains(api, users, ws)["disposals"][0]
    assert D(d["cost_usd"]) == 0 and D(d["gain_ngn"]) == D("182000.00")


def test_a_reward_day_needs_an_official_rate(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "reward", "2026-07-01", asset="ETH", units=D("0.1"), usd_amount=D("300"))
    data = gains(api, users, ws)
    assert data["blocked"] and data["missing_rates"] == ["2026-07-01"]
    rows = api(users[0]).get(url(ws, "rates/")).json()["rows"]
    assert any(r["on"] == "2026-07-01" and r["needed"] for r in rows)


def test_marks_are_checked_when_saved(ws, accounts, users, api):
    c = api(users[0])
    base = {"account": accounts["bin"].pk, "occurred_on": "2026-11-08", "asset": "USDT", "units": "100", "fiat_amount": "182000", "category": 2}
    ok = c.post(url(ws, "transactions/"), dict(base, kind="p2p_sale", off_platform=True), format="json")
    assert ok.status_code == 201 and ok.json()["off_platform"] is True
    bad = c.post(url(ws, "transactions/"), dict(base, kind="sale", off_platform=True, reference="x"), format="json")
    assert bad.status_code == 400 and "directly with a person" in str(bad.json())
    reward = {"account": accounts["bin"].pk, "occurred_on": "2026-11-08", "kind": "reward", "asset": "XYZ", "units": "5"}
    assert c.post(url(ws, "transactions/"), dict(reward, no_market_value=True), format="json").status_code == 201
    valued = c.post(url(ws, "transactions/"), dict(reward, usd_amount="10", no_market_value=True), format="json")
    assert valued.status_code == 400 and "no market price" in str(valued.json())


def test_off_platform_sales_get_no_withholding_credit_and_are_totalled(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-06-05", asset="BTC", units=D("0.02"), fiat_amount=D("1200000"))
    mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="BTC", units=D("0.01"), fiat_amount=D("1001000"), category=1)
    direct = mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="BTC", units=D("0.01"), fiat_amount=D("910000"), category=1, off_platform=True)
    mk(ws, accounts["bin"], "buy", "2026-11-03", asset="USDT", units=D("50"), fiat_amount=D("91000"), off_platform=True)
    data = gains(api, users, ws)
    y = year(data, 2026)
    assert D(y["expected_wht_ngn"]) == D("10010.00")  # 1% of the platform sale only; nobody withholds on a direct trade
    flags = {d["id"]: d["off_platform"] for d in data["disposals"]}
    assert flags[direct.tag] is True and list(flags.values()).count(True) == 1
    sr = data["self_reported"]
    assert len(sr) == 1 and sr[0]["year"] == 2026
    assert sr[0]["sales"] == 1 and D(sr[0]["proceeds_ngn"]) == D("910000.00")
    assert D(sr[0]["gain_ngn"]) == D("910000") - D("600000") * D("1820") / D("1500")  # $500 back on $400 paid, at 1,820
    assert sr[0]["purchases"] == 1 and D(sr[0]["paid_ngn"]) == D("91000.00")


def test_marking_a_trade_off_platform_changes_the_fingerprint(ws, accounts, rates):
    t = mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="USDT", units=D("100"), fiat_amount=D("182000"), category=2)
    before = services.current_fingerprint(ws)
    t.off_platform = True
    t.save()
    assert services.current_fingerprint(ws) != before


def test_owner_can_value_a_reward_or_mark_it_unvalued(ws, accounts, rates, users, api):
    t = mk(ws, accounts["bin"], "reward", "2026-06-05", asset="ETH", units=D("0.1"))
    path = url(ws, "rewards/%d/value/" % t.pk)
    assert api(users[1]).post(path, {"usd_amount": "300"}, format="json").status_code == 403  # the accountant reads, the owner changes
    assert api(users[0]).post(path, {"usd_amount": "0"}, format="json").status_code == 400
    r = api(users[0]).post(path, {"usd_amount": "300"}, format="json")
    assert r.status_code == 200 and D(r.json()["usd_amount"]) == D("300") and r.json()["no_market_value"] is False
    assert D(gains(api, users, ws)["rewards"][0]["income_ngn"]) == D("450000.00")
    r = api(users[0]).post(path, {"no_market_value": True}, format="json")
    assert r.status_code == 200 and r.json()["usd_amount"] is None and r.json()["no_market_value"] is True
    assert ws.audit.filter(action="Set the value of a reward").count() == 2
    sale = mk(ws, accounts["bin"], "sale", "2026-11-08", asset="ETH", units=D("0.1"), fiat_amount=D("637000"))
    assert api(users[0]).post(url(ws, "rewards/%d/value/" % sale.pk), {"usd_amount": "1"}, format="json").status_code == 404
