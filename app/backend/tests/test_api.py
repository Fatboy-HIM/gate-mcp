from datetime import date
from decimal import Decimal as D

import pytest
from django.test import Client

from ledger import audit, services
from ledger.models import BalanceStatement, Match, SignOff, Transaction
from .conftest import mk


def url(ws, path):
    return "/api/workspaces/%d/%s" % (ws.pk, path)


# ── access ──
def test_strangers_get_404_and_anonymous_get_403(ws, users, api):
    assert api(users[2]).get(url(ws, "")).status_code == 404  # existence is not revealed
    from rest_framework.test import APIClient
    assert APIClient().get(url(ws, "")).status_code in (401, 403)


def test_accountant_cannot_add_transactions_or_link(ws, accounts, users, api):
    body = {"account": accounts["gtb"].pk, "occurred_on": "2026-11-08", "kind": "bank_in", "fiat_amount": "100.00"}
    assert api(users[1]).post(url(ws, "transactions/"), body, format="json").status_code == 403
    assert api(users[0]).post(url(ws, "transactions/"), body, format="json").status_code == 201


def test_account_from_another_workspace_is_refused(ws, accounts, users, api):
    from ledger.models import Account, Membership, Workspace
    other = Workspace.objects.create(name="Other")
    Membership.objects.create(workspace=other, user=users[0], role="owner")
    foreign = Account.objects.create(workspace=other, name="Foreign", kind="bank")
    r = api(users[0]).post(url(ws, "transactions/"), {"account": foreign.pk, "occurred_on": "2026-11-08", "kind": "bank_in", "fiat_amount": "1.00"}, format="json")
    assert r.status_code == 400


def test_database_rule_violations_come_back_as_400_not_500(ws, accounts, users, api):
    r = api(users[0]).post(url(ws, "transactions/"), {"account": accounts["gtb"].pk, "occurred_on": "2026-11-08", "kind": "buy", "asset": "BTC", "units": "0", "fiat_amount": "5.00"}, format="json")
    assert r.status_code == 400


def test_floats_in_money_fields_are_refused(ws, users, api):
    r = api(users[0]).patch(url(ws, ""), {"other_income_ngn": 2400000.5}, format="json")
    assert r.status_code == 400
    assert api(users[0]).patch(url(ws, ""), {"other_income_ngn": "2400000.50"}, format="json").status_code == 200


# ── the NRS worked example, end to end through the API ──
def test_illustration_2_through_the_api(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-01-05", asset="BTC", units=D("0.01"), fiat_amount=D("1000000"))
    mk(ws, accounts["bin"], "sale", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"))
    r = api(users[0]).get(url(ws, "gains/")).json()
    assert r["blocked"] is False
    assert r["disposals"][0]["gain_ngn"] == "470000.00"
    y = r["years"][0]
    assert y["year"] == 2026 and y["taxable_gain_ngn"] == "470000.00"
    assert y["expected_wht_ngn"] == "19700.00"  # 1% of 1,970,000
    assert D(r["lineage"][0]["sold"]) == D("0.01") and D(r["lineage"][0]["remaining"]) == 0


def test_missing_rate_blocks_instead_of_guessing(ws, accounts, users, api):
    mk(ws, accounts["bin"], "buy", "2026-01-05", asset="BTC", units=D("1"), fiat_amount=D("1000"))
    r = api(users[0]).get(url(ws, "gains/")).json()
    assert r["blocked"] and r["missing_rates"] == ["2026-01-05"]
    items = api(users[0]).get(url(ws, "review/")).json()["items"]
    assert any(i["type"] == "rate" and i["severity"] == "BLOCK" for i in items)


def test_sale_without_a_purchase_is_flagged_not_given_zero_cost(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "sale", "2026-06-05", asset="BTC", units=D("1"), fiat_amount=D("1500000"))
    items = api(users[0]).get(url(ws, "review/")).json()["items"]
    assert any(i["type"] == "basis" and i["severity"] == "BLOCK" for i in items)


def test_method_locks_when_the_pack_is_first_prepared(ws, accounts, rates, users, api):
    me = api(users[0])
    assert me.patch(url(ws, ""), {"method": "WAC"}, format="json").status_code == 200
    me.post(url(ws, "signoff/prepare/"))  # nothing blocks an empty book, so this locks the method
    ws.refresh_from_db()
    assert ws.method_locked_at is not None
    assert me.patch(url(ws, ""), {"method": "FIFO"}, format="json").status_code == 409
    assert me.patch(url(ws, ""), {"method": "WAC"}, format="json").status_code == 200  # same value is fine


# ── review queue and batch bar ──
def seed_p2p(ws, accounts):
    s = {}
    s["exact"] = mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="USDT", units=D("300"), fiat_amount=D("546000"), reference="BY-3310")
    s["near"] = mk(ws, accounts["bin"], "p2p_sale", "2026-11-01", asset="USDT", units=D("220"), fiat_amount=D("398640"), reference="B41092")
    s["none"] = mk(ws, accounts["bin"], "p2p_sale", "2026-10-29", asset="USDT", units=D("180"), fiat_amount=D("329220"), reference="B40990")
    s["c_exact"] = mk(ws, accounts["gtb"], "bank_in", "2026-11-08", fiat_amount=D("546000"))
    s["c_near"] = mk(ws, accounts["gtb"], "bank_in", "2026-11-01", fiat_amount=D("399000"))
    s["debit"] = mk(ws, accounts["opay"], "bank_out", "2026-10-29", fiat_amount=D("-75000"), description="Debit with no narration")
    return s


def test_batch_links_only_exact_matches_and_reports_the_rest(ws, accounts, users, api):
    s = seed_p2p(ws, accounts)
    r = api(users[0]).post(url(ws, "review/batch/"), {"action": "link_exact", "ids": [s["exact"].pk, s["near"].pk, s["none"].pk, 999999]}, format="json")
    assert r.status_code == 200
    body = r.json()
    assert body["linked"] == 1
    assert sorted(body["left_for_review"]) == sorted([s["near"].pk, s["none"].pk])
    assert body["unknown_ids"] == [999999]
    assert Match.objects.get(sale=s["exact"]).credit_id == s["c_exact"].pk
    assert audit.verify(ws)["intact"]
    # running it again changes nothing
    again = api(users[0]).post(url(ws, "review/batch/"), {"action": "link_exact", "ids": [s["exact"].pk]}, format="json").json()
    assert again["linked"] == 0


def test_batch_rejects_bad_input_and_non_owner(ws, accounts, users, api):
    s = seed_p2p(ws, accounts)
    me = api(users[0])
    assert me.post(url(ws, "review/batch/"), {"action": "link_exact", "ids": []}, format="json").status_code == 400
    assert me.post(url(ws, "review/batch/"), {"action": "link_exact", "ids": ["1"]}, format="json").status_code == 400
    assert me.post(url(ws, "review/batch/"), {"action": "nuke", "ids": [1]}, format="json").status_code == 400
    assert api(users[1]).post(url(ws, "review/batch/"), {"action": "link_exact", "ids": [s["exact"].pk]}, format="json").status_code == 403


def test_batch_categorise_needs_a_note_and_changes_nothing_without_it(ws, accounts, users, api):
    s = seed_p2p(ws, accounts)
    me = api(users[0])
    assert me.post(url(ws, "review/batch/"), {"action": "categorise", "ids": [s["debit"].pk], "note": " "}, format="json").status_code == 400
    r = me.post(url(ws, "review/batch/"), {"action": "categorise", "ids": [s["debit"].pk], "note": "Categorised as business expense"}, format="json")
    assert r.json()["categorised"] == 1
    types = [i["type"] for i in me.get(url(ws, "review/")).json()["items"]]
    assert "debit" not in types


def test_total_counts_each_transaction_once(ws, accounts, users, api):
    s = seed_p2p(ws, accounts)
    items = services.review_items(ws)
    sale = [i for i in items if i["tx"] == s["none"].pk]
    dup = sale + [dict(sale[0], id="basis:dup", type="basis")]
    assert services.total_stake(dup) == sale[0]["stake"]
    assert services.total_stake(items) >= sum(i["stake"] for i in items if i["type"] == "sale")


def test_linking_with_a_difference_needs_explicit_acceptance(ws, accounts, users, api):
    s = seed_p2p(ws, accounts)
    me = api(users[0])
    body = {"sale": s["near"].pk, "credit": s["c_near"].pk}
    r = me.post(url(ws, "matches/"), body, format="json")
    assert r.status_code == 409 and r.json()["code"] == "difference"
    assert me.post(url(ws, "matches/"), {**body, "accept_difference": True}, format="json").status_code == 201
    assert Match.objects.get(sale=s["near"]).difference == D("360.00")


# ── balance proof ──
def seed_opay(ws, accounts):
    mk(ws, accounts["opay"], "bank_out", "2026-11-02", fiat_amount=D("-15000"), label="Business expense")
    mk(ws, accounts["opay"], "bank_in", "2026-11-03", fiat_amount=D("272250"))
    mk(ws, accounts["opay"], "bank_in", "2026-11-09", fiat_amount=D("150000"))
    BalanceStatement.objects.create(workspace=ws, account=accounts["opay"], as_of=date(2026, 12, 7), closing=D("875892.00"))


def test_balance_proof_difference_explain_attest_and_staleness(ws, accounts, users, api):
    seed_opay(ws, accounts)
    owner, acc = api(users[0]), api(users[1])
    row = owner.get(url(ws, "balance-proof/")).json()
    opay = next(r for r in row if r["name"] == "Opay")
    assert opay["proof"]["expected"] == "877250.00" and opay["proof"]["difference"] == "-1358.00" and opay["proof"]["state"] == "differs"
    assert any(i["type"] == "balance" for i in owner.get(url(ws, "review/")).json()["items"])
    a = accounts["opay"].pk
    assert acc.post(url(ws, "balance-proof/attest/"), {"accounts": [a]}, format="json").status_code == 400  # differs, no reason yet
    assert owner.post(url(ws, "balance-proof/attest/"), {"accounts": [a]}, format="json").status_code == 403  # only the accountant
    assert owner.post(url(ws, "balance-proof/explain/"), {"account": a, "reason": "A bank charge is missing from the imported file"}, format="json").status_code == 200
    opay = next(r for r in owner.get(url(ws, "balance-proof/")).json() if r["name"] == "Opay")
    assert opay["proof"]["state"] == "explained"
    assert not any(i["type"] == "balance" for i in owner.get(url(ws, "review/")).json()["items"])
    assert acc.post(url(ws, "balance-proof/attest/"), {"accounts": [a]}, format="json").status_code == 200
    opay = next(r for r in owner.get(url(ws, "balance-proof/")).json() if r["name"] == "Opay")
    assert opay["attested"] == "attested" and opay["attested_by"] == "adaeze"
    # the owner enters a different statement balance: the attestation no longer counts, and the old reason no longer fits
    assert owner.post(url(ws, "balance-proof/statement/"), {"account": a, "as_of": "2026-12-07", "closing": "875000.00"}, format="json").status_code == 200
    opay = next(r for r in owner.get(url(ws, "balance-proof/")).json() if r["name"] == "Opay")
    assert opay["attested"] == "stale" and opay["proof"]["state"] == "differs"


def test_explaining_a_balance_that_agrees_is_refused(ws, accounts, users, api):
    seed_opay(ws, accounts)
    BalanceStatement.objects.filter(account=accounts["opay"]).update(closing=D("877250.00"))
    r = api(users[0]).post(url(ws, "balance-proof/explain/"), {"account": accounts["opay"].pk, "reason": "x"}, format="json")
    assert r.status_code == 400 and r.json()["code"] == "no_difference"


def test_statement_validation(ws, accounts, users, api):
    me = api(users[0]); a = accounts["opay"].pk
    assert me.post(url(ws, "balance-proof/statement/"), {"account": a, "as_of": "not-a-date", "closing": "1.00"}, format="json").status_code == 400
    assert me.post(url(ws, "balance-proof/statement/"), {"account": a, "as_of": "2026-12-07", "closing": -5}, format="json").status_code == 400
    assert me.post(url(ws, "balance-proof/statement/"), {"account": a, "as_of": "2026-12-07", "closing": "abc"}, format="json").status_code == 400
    assert me.post(url(ws, "balance-proof/statement/"), {"account": accounts["bin"].pk, "as_of": "2026-12-07", "closing": "1.00"}, format="json").status_code == 400  # not a bank account


# ── sign-off, lock, reopen ──
def clean_book(ws, accounts):
    seed_opay(ws, accounts)
    BalanceStatement.objects.filter(account=accounts["opay"]).update(closing=D("877250.00"))
    BalanceStatement.objects.create(workspace=ws, account=accounts["gtb"], as_of=date(2026, 12, 7), closing=D("433000.00"))


def test_full_signoff_flow_with_lock_and_reopen(ws, accounts, rates, users, api):
    clean_book(ws, accounts)
    owner, acc = api(users[0]), api(users[1])
    mk(ws, accounts["bin"], "buy", "2026-10-01", asset="USDT", units=D("300"), usd_amount=D("300"))  # the sale needs a purchase behind it
    sale = mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="USDT", units=D("300"), fiat_amount=D("546000"), reference="BY-3310")
    credit = mk(ws, accounts["gtb"], "bank_in", "2026-11-08", fiat_amount=D("546000"))
    BalanceStatement.objects.filter(account=accounts["gtb"]).update(closing=D("979000.00"))
    r = owner.post(url(ws, "signoff/prepare/"))
    assert r.status_code == 409 and r.json()["code"] == "blocked"  # the sale is not linked
    assert owner.post(url(ws, "matches/"), {"sale": sale.pk, "credit": credit.pk}, format="json").status_code == 201
    assert acc.post(url(ws, "signoff/prepare/")).status_code == 403  # the owner prepares
    fp = owner.post(url(ws, "signoff/prepare/")).json()["fingerprint"]
    assert len(fp) == 64
    state = owner.get(url(ws, "")).json()["signoff"]
    assert state["prepared_by"] == "jessie" and state["fingerprint"] == fp[:12] and not state["locked"] and state["approved_by"] is None
    r = acc.post(url(ws, "signoff/approve/"))
    assert r.status_code == 409 and r.json()["code"] == "rules"
    assert owner.post(url(ws, "rules/confirm/")).status_code == 403
    assert acc.post(url(ws, "rules/confirm/")).status_code == 200
    assert owner.post(url(ws, "signoff/approve/")).status_code == 403
    assert acc.post(url(ws, "signoff/approve/")).status_code == 200
    assert SignOff.objects.get(workspace=ws).locked
    state = acc.get(url(ws, "")).json()["signoff"]
    assert state["locked"] and state["approved_by"] == "adaeze" and state["approved_at"]
    # locked: nothing can change
    assert owner.post(url(ws, "transactions/"), {"account": accounts["gtb"].pk, "occurred_on": "2026-11-09", "kind": "bank_in", "fiat_amount": "1.00"}, format="json").status_code == 409
    assert owner.patch(url(ws, ""), {"deduct_fees": True}, format="json").status_code == 409
    assert owner.post(url(ws, "balance-proof/statement/"), {"account": accounts["gtb"].pk, "as_of": "2026-12-07", "closing": "1.00"}, format="json").status_code == 409
    # reopening needs a real reason
    assert acc.post(url(ws, "signoff/reopen/"), {"reason": "short"}, format="json").status_code == 400
    assert acc.post(url(ws, "signoff/reopen/"), {"reason": "Late bank charge found"}, format="json").status_code == 200
    assert not SignOff.objects.get(workspace=ws).locked
    state = owner.get(url(ws, "")).json()["signoff"]
    assert not state["locked"] and state["approved_by"] is None
    log = owner.get(url(ws, "audit/")).json()
    assert log["verify"]["intact"] and log["entries"][0]["action"].startswith("Reopened the sign-off. Reason: Late bank charge")


def test_approval_is_refused_when_the_books_changed_after_preparing(ws, accounts, rates, users, api):
    clean_book(ws, accounts)
    BalanceStatement.objects.filter(account=accounts["gtb"]).update(closing=D("433000.00"))
    owner, acc = api(users[0]), api(users[1])
    owner.post(url(ws, "signoff/prepare/"))
    acc.post(url(ws, "rules/confirm/"))
    owner.post(url(ws, "transactions/"), {"account": accounts["opay"].pk, "occurred_on": "2026-11-20", "kind": "bank_out", "fiat_amount": "-10.00", "label": "Rent"}, format="json")
    r = acc.post(url(ws, "signoff/approve/"))
    assert r.status_code == 409 and r.json()["code"] == "stale"


def test_the_preparer_cannot_approve_their_own_pack(ws, accounts, users):
    clean_book(ws, accounts)
    BalanceStatement.objects.filter(account=accounts["gtb"]).update(closing=D("433000.00"))
    adaeze = users[1]
    services.confirm_rules(ws, adaeze, "accountant")
    so = SignOff.objects.create(workspace=ws, prepared_by=adaeze, prepared_fp=services.current_fingerprint(ws))
    with pytest.raises(services.Refused) as e:
        services.approve(ws, adaeze, "accountant")
    assert e.value.code == "same_person"


def test_reopening_something_not_approved_is_refused(ws, users, api):
    assert api(users[1]).post(url(ws, "signoff/reopen/"), {"reason": "Because I want to"}, format="json").status_code == 409


# ── login, CSRF, rates ──
def test_login_requires_csrf_and_is_rate_limited(db, users):
    c = Client(enforce_csrf_checks=True)
    assert c.post("/api/auth/login/", {"username": "jessie", "password": "x"}, content_type="application/json").status_code == 403
    token = c.get("/api/auth/csrf/").json()["csrfToken"]
    h = {"HTTP_X_CSRFTOKEN": token}
    bad = c.post("/api/auth/login/", {"username": "jessie", "password": "wrong"}, content_type="application/json", **h)
    assert bad.status_code == 400
    ok = c.post("/api/auth/login/", {"username": "jessie", "password": "correct-horse-battery-1"}, content_type="application/json", **h)
    assert ok.status_code == 200
    assert c.get("/api/auth/me/").json()["username"] == "jessie"
    from django.core.cache import cache
    cache.clear()
    codes = [Client(enforce_csrf_checks=False).post("/api/auth/login/", {"username": "attacker", "password": "p%d" % i}, content_type="application/json").status_code for i in range(12)]
    assert codes[:10] == [400] * 10 and codes[10:] == [429, 429]
    cache.clear()


def test_rates_import_is_staff_only_and_validates(db, users, api):
    body = {"rates": [{"on": "2026-11-27", "naira_per_usd": "1500.25", "source": "CBN"}]}
    assert api(users[0]).post("/api/rates/", body, format="json").status_code == 403
    users[0].is_staff = True; users[0].save()
    assert api(users[0]).post("/api/rates/", body, format="json").json() == {"loaded": 1, "changed": 0, "unchanged": 0}
    assert api(users[0]).post("/api/rates/", {"rates": [{"on": "2026-11-27", "naira_per_usd": "0"}]}, format="json").status_code == 400
    assert api(users[0]).post("/api/rates/", {"rates": [{"on": "nope", "naira_per_usd": "1"}]}, format="json").status_code == 400
    assert api(users[0]).post("/api/rates/", {"rates": [{"on": "2026-11-27", "naira_per_usd": 1500.5}]}, format="json").status_code == 400


def test_credit_candidates_rank_the_nearest_credit_first_and_stay_with_the_owner(ws, accounts, rates, users, api):
    clean_book(ws, accounts)
    sale = mk(ws, accounts["bin"], "p2p_sale", "2026-11-01", asset="USDT", units=D("220"), fiat_amount=D("398640"), reference="B41092")
    near = mk(ws, accounts["gtb"], "bank_in", "2026-11-01", fiat_amount=D("399000"))
    exact = mk(ws, accounts["gtb"], "bank_in", "2026-11-02", fiat_amount=D("398640"))
    far = mk(ws, accounts["gtb"], "bank_in", "2026-06-01", fiat_amount=D("5000"))
    owner, acc = api(users[0]), api(users[1])
    rows = owner.get(url(ws, "sales/%d/credits/" % sale.pk)).json()
    assert [r["id"] for r in rows] == [exact.pk, near.pk]  # the unrelated credit is not offered
    assert rows[0]["difference"] == "0.00" and rows[1]["difference"] == "360.00"
    everything = owner.get(url(ws, "sales/%d/credits/?all=1" % sale.pk)).json()
    assert {exact.pk, near.pk, far.pk} <= {r["id"] for r in everything}  # the full list also has credits the scoring rejects
    assert acc.get(url(ws, "sales/%d/credits/" % sale.pk)).status_code == 403
    # a linked credit is no longer offered
    assert owner.post(url(ws, "matches/"), {"sale": sale.pk, "credit": exact.pk}, format="json").status_code == 201
    assert [r["id"] for r in owner.get(url(ws, "sales/%d/credits/" % sale.pk)).json()] == [near.pk]
    # only sales have candidates
    assert owner.get(url(ws, "sales/%d/credits/" % near.pk)).status_code == 400


def test_no_tax_figure_is_given_for_a_company_or_for_a_year_before_the_method_applies(ws, accounts, rates, users, api):
    mk(ws, accounts["bin"], "buy", "2026-01-05", asset="BTC", units=D("0.01"), fiat_amount=D("1000000"))
    mk(ws, accounts["bin"], "sale", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"))
    c = api(users[0])
    assert c.get(url(ws, "gains/")).json()["years"][0]["extra_tax_ngn"] is not None
    ws.taxpayer_type = "company"
    ws.save()
    y = c.get(url(ws, "gains/")).json()["years"][0]
    assert y["taxable_gain_ngn"] == "470000.00" and y["extra_tax_ngn"] is None and y["balance_ngn"] is None and y["expected_wht_ngn"] is None
    ws.taxpayer_type, ws.first_dollar_year = "individual", 2027
    ws.save()
    y = c.get(url(ws, "gains/")).json()["years"][0]
    assert y["before_start_year"] is True and y["balance_ngn"] is None


# ── kinds added after the circular gap review ──
def _post_tx(c, ws, acct, **kw):
    return c.post(url(ws, "transactions/"), {"account": acct.pk, "occurred_on": "2026-06-05", **kw}, format="json")


def test_new_kinds_flow_through_to_the_report(ws, users, api, accounts, rates):
    c = api(users[0])
    a = accounts["bin"]
    assert _post_tx(c, ws, a, kind="buy", occurred_on="2026-01-05", asset="BTC", units="1", fiat_amount="1000000").status_code == 201
    assert _post_tx(c, ws, a, kind="gift_out", occurred_on="2026-02-01", asset="BTC", units="0.25").status_code == 201
    assert _post_tx(c, ws, a, kind="convert", occurred_on="2026-03-01", asset="BTC", units="0.25", counter_asset="WBTC", counter_units="0.25").status_code == 201
    assert _post_tx(c, ws, a, kind="spend", asset="BTC", units="0.1", usd_amount="200").status_code == 201
    g = c.get(url(ws, "gains/")).json()
    assert not g["blocked"]
    modes = {d["description"] or d["id"]: d["mode"] for d in g["disposals"]}
    assert sorted(d["mode"] for d in g["disposals"]) == ["convert", "gift", "sale"]
    assert len(g["years"]) == 1 and g["years"][0]["disposals"] == 1  # only the spend is a disposal for the year
    assert any("Wrapped, bridged" in w for w in g["warnings"]) and any("goods or services" in w for w in g["warnings"])


def test_gift_in_without_a_cost_is_refused_not_guessed(ws, users, api, accounts, rates):
    c = api(users[0])
    assert _post_tx(c, ws, accounts["bin"], kind="gift_in", asset="BTC", units="1").status_code == 201
    g = c.get(url(ws, "gains/")).json()
    assert g["blocked"] and "needs its cost" in g["problems"][0]["problem"]


def test_database_refuses_spend_without_value_and_convert_without_target(ws, accounts, rates):
    from django.db import IntegrityError, transaction
    for kw in ({"kind": "spend", "asset": "BTC", "units": D("1")}, {"kind": "convert", "asset": "ETH", "units": D("1")},
               {"kind": "liquidation", "asset": "BTC", "units": D("1")}, {"kind": "gift_out", "asset": "BTC"}):
        with pytest.raises(IntegrityError), transaction.atomic():
            mk(ws, accounts["bin"], on="2026-06-05", **kw) if False else Transaction.objects.create(workspace=ws, account=accounts["bin"], occurred_on=date(2026, 6, 5), **kw)


def test_airdrop_with_no_value_is_nil_cost_and_the_report_says_so(ws, users, api, accounts, rates):
    c = api(users[0])
    a = accounts["bin"]
    _post_tx(c, ws, a, kind="reward", occurred_on="2026-01-05", asset="XYZ", units="10")
    _post_tx(c, ws, a, kind="sale", asset="XYZ", units="10", fiat_amount="150000")
    g = c.get(url(ws, "gains/")).json()
    assert g["disposals"][0]["cost_usd"] == "0" or float(g["disposals"][0]["cost_usd"]) == 0
    assert float(g["disposals"][0]["gain_usd"]) == 100  # 150,000 / 1,500, none of it covered by cost
    assert any("nil cost" in w for w in g["warnings"])


def test_stablecoin_withholding_note_appears_when_stablecoins_are_held(ws, users, api, accounts, rates):
    c = api(users[0])
    _post_tx(c, ws, accounts["bin"], kind="buy", occurred_on="2026-01-05", asset="USDT", units="100", fiat_amount="100000")
    g = c.get(url(ws, "gains/")).json()
    assert any("1 January 2027" in w and "not settled" in w for w in g["warnings"])
