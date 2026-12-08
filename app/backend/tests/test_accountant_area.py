import csv
import io
import json
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth import get_user_model

from ledger.models import Account, AccountantNote, DataRequest, Membership, SignOff
from .conftest import mk


def u(ws, path=""):
    return "/api/workspaces/%d/%s" % (ws.pk, path)


# ── the accountant's area is closed to the owner ──
@pytest.mark.parametrize("path", ["accountant/", "accountant/notes/"])
def test_owner_cannot_open_the_accountant_area(ws, users, api, path):
    r = api(users[0]).get(u(ws, path))
    assert r.status_code == 403 and r.json()["detail"] == "This area is for the accountant only."


def test_owner_cannot_write_accountant_notes(ws, users, api):
    r = api(users[0]).post(u(ws, "accountant/notes/"), {"body": "x"}, format="json")
    assert r.status_code == 403 and AccountantNote.objects.count() == 0


def test_strangers_get_404_on_the_accountant_area(ws, users, api):
    assert api(users[2]).get(u(ws, "accountant/")).status_code == 404


def test_a_revoked_accountant_loses_the_area(ws, users, api):
    Membership.objects.filter(user=users[1]).update(revoked=True)
    assert api(users[1]).get(u(ws, "accountant/")).status_code == 404


def test_an_accountant_whose_access_has_ended_loses_the_area(ws, users, api):
    Membership.objects.filter(user=users[1]).update(access_ends=date.today() - timedelta(days=1))
    assert api(users[1]).get(u(ws, "accountant/")).status_code == 404


def test_accountant_overview_shows_the_work(ws, accounts, users, api):
    mk(ws, accounts["gtb"], "bank_in", "2026-11-01", fiat_amount=D("1000.00"))
    r = api(users[1]).get(u(ws, "accountant/"))
    assert r.status_code == 200
    d = r.json()
    assert d["workspace"]["name"] == "Jessie I." and d["signoff"]["locked"] is False and d["rules"]["reviewed"] is False
    assert {a["name"] for a in d["accounts"]} == {"GTBank", "Opay"} and all(a["state"] == "no_statement" for a in d["accounts"])
    assert "tax_id" not in json.dumps(d)


def test_private_notes_stay_private_and_out_of_the_audit_log(ws, users, api):
    acct = api(users[1])
    r = acct.post(u(ws, "accountant/notes/"), {"body": "Client may have a second Opay account. Ask."}, format="json")
    assert r.status_code == 201 and r.json()["author"] == "adaeze"
    assert acct.get(u(ws, "accountant/notes/")).json()[0]["body"].startswith("Client may")
    assert "second Opay" not in json.dumps(api(users[0]).get(u(ws, "audit/")).json())
    assert "second Opay" not in json.dumps(api(users[0]).get(u(ws)).json())
    assert acct.post(u(ws, "accountant/notes/"), {"body": "  "}, format="json").status_code == 400
    assert acct.post(u(ws, "accountant/notes/"), {"body": "x" * 2001}, format="json").status_code == 400


# ── reopening ──
def lock(ws, users):
    SignOff.objects.update_or_create(workspace=ws, defaults=dict(prepared_by=users[0], approved_by=users[1], locked=True))


def test_owner_cannot_reopen_an_approved_pack(ws, users, api):
    lock(ws, users)
    r = api(users[0]).post(u(ws, "signoff/reopen/"), {"reason": "I changed my mind about a number"}, format="json")
    assert r.status_code == 403 and r.json()["code"] == "role"
    assert SignOff.objects.get(workspace=ws).locked is True


def test_owner_can_ask_for_a_reopen_and_the_accountant_sees_it(ws, users, api):
    lock(ws, users)
    assert api(users[0]).post(u(ws, "signoff/request-reopen/"), {"reason": "x"}, format="json").status_code == 400
    r = api(users[0]).post(u(ws, "signoff/request-reopen/"), {"reason": "A bank charge was missed in November"}, format="json")
    assert r.status_code == 200
    asks = api(users[1]).get(u(ws, "accountant/")).json()["reopen_requests"]
    assert asks and asks[0]["by"] == "jessie" and "bank charge" in asks[0]["text"]
    assert SignOff.objects.get(workspace=ws).locked is True  # asking does not reopen anything
    assert api(users[1]).post(u(ws, "signoff/reopen/"), {"reason": "Owner reported a missed bank charge"}, format="json").status_code == 200


def test_accountant_cannot_make_a_reopen_request_and_it_needs_a_lock(ws, users, api):
    assert api(users[1]).post(u(ws, "signoff/request-reopen/"), {"reason": "A long enough reason"}, format="json").status_code == 403
    assert api(users[0]).post(u(ws, "signoff/request-reopen/"), {"reason": "A long enough reason"}, format="json").status_code == 409


# ── team ──
def test_owner_invites_lists_and_removes_an_accountant(ws, users, api):
    new = get_user_model().objects.create_user("kemi", password="correct-horse-battery-4", email="kemi@example.com")
    c = api(users[0])
    r = c.post(u(ws, "team/"), {"username": "KEMI", "access_ends": (date.today() + timedelta(days=90)).isoformat()}, format="json")
    assert r.status_code == 201 and r.json()["role"] == "accountant" and r.json()["email"].endswith("@example.com") and "kemi@" not in r.json()["email"]
    rows = c.get(u(ws, "team/")).json()
    assert [x["username"] for x in rows] == ["jessie", "adaeze", "kemi"] or {x["username"] for x in rows} == {"jessie", "adaeze", "kemi"}
    mid = r.json()["id"]
    assert api(new).get(u(ws, "accountant/")).status_code == 200
    assert c.patch(u(ws, "team/%d/" % mid), {"revoked": True}, format="json").status_code == 200
    assert api(new).get(u(ws, "accountant/")).status_code == 404
    assert c.post(u(ws, "team/"), {"username": "kemi"}, format="json").status_code == 201  # can be let back in


def test_only_the_owner_manages_the_team(ws, users, api):
    assert api(users[1]).get(u(ws, "team/")).status_code == 403
    assert api(users[1]).post(u(ws, "team/"), {"username": "stranger"}, format="json").status_code == 403
    assert api(users[2]).get(u(ws, "team/")).status_code == 404


def test_team_edge_cases(ws, users, api):
    c = api(users[0])
    assert c.post(u(ws, "team/"), {"username": "nobody"}, format="json").status_code == 400
    assert c.post(u(ws, "team/"), {"username": "jessie"}, format="json").status_code == 400
    assert c.post(u(ws, "team/"), {"username": "stranger", "access_ends": "2020-01-01"}, format="json").status_code == 400
    assert c.post(u(ws, "team/"), {"username": "stranger", "access_ends": "soon"}, format="json").status_code == 400
    owner_row = Membership.objects.get(workspace=ws, user=users[0])
    assert c.patch(u(ws, "team/%d/" % owner_row.pk), {"revoked": True}, format="json").status_code == 400
    assert c.patch(u(ws, "team/99999/"), {"revoked": True}, format="json").status_code == 404


def test_inviting_needs_a_fresh_password_check(ws, users, api):
    r = api(users[0], fresh=False).post(u(ws, "team/"), {"username": "stranger"}, format="json")
    assert r.status_code == 403 and r.json()["code"] == "reauth"


def test_team_changes_are_in_the_audit_log(ws, users, api):
    api(users[0]).post(u(ws, "team/"), {"username": "stranger"}, format="json")
    assert "Gave stranger access as accountant" in json.dumps(api(users[0]).get(u(ws, "audit/")).json())


# ── accounts ──
def test_owner_adds_renames_and_archives_accounts(ws, accounts, users, api):
    c = api(users[0])
    r = c.post(u(ws, "accounts/"), {"name": "Kuda", "kind": "bank", "opening_balance": "47500000.00", "opening_as_of": "2026-10-29"}, format="json")
    assert r.status_code == 201 and r.json()["opening_balance"] == "47500000.00"
    aid = r.json()["id"]
    assert c.post(u(ws, "accounts/"), {"name": "Kuda", "kind": "bank"}, format="json").status_code == 400  # duplicate name
    assert c.patch(u(ws, "accounts/%d/" % aid), {"name": "Kuda MFB"}, format="json").json()["name"] == "Kuda MFB"
    names = lambda: {p["name"] for p in c.get(u(ws, "balance-proof/")).json()}
    assert "Kuda MFB" in names()
    assert c.patch(u(ws, "accounts/%d/" % aid), {"archived": True}, format="json").json()["archived"] is True
    assert "Kuda MFB" not in names()


def test_account_input_is_checked(ws, accounts, users, api):
    c = api(users[0])
    for bad in ({"name": "", "kind": "bank"}, {"name": "x" * 81, "kind": "bank"}, {"name": "A", "kind": "piggy"},
                {"name": "B", "kind": "bank", "opening_balance": "100"}, {"name": "C", "kind": "bank", "opening_balance": 5.5, "opening_as_of": "2026-01-01"},
                {"name": "D", "kind": "bank", "opening_balance": "5", "opening_as_of": "yesterday"}):
        assert c.post(u(ws, "accounts/"), bad, format="json").status_code == 400, bad


def test_accountant_can_list_but_not_change_accounts_and_nothing_changes_when_locked(ws, accounts, users, api):
    assert len(api(users[1]).get(u(ws, "accounts/")).json()) == 3
    assert api(users[1]).post(u(ws, "accounts/"), {"name": "Z", "kind": "wallet"}, format="json").status_code == 403
    assert api(users[1]).patch(u(ws, "accounts/%d/" % accounts["gtb"].pk), {"name": "Z"}, format="json").status_code == 403
    lock(ws, users)
    assert api(users[0]).post(u(ws, "accounts/"), {"name": "Z", "kind": "wallet"}, format="json").status_code == 409


def test_account_from_another_workspace_is_not_found(ws, accounts, users, api):
    from ledger.models import Workspace
    other = Workspace.objects.create(name="Other")
    Membership.objects.create(workspace=other, user=users[0], role="owner")
    foreign = Account.objects.create(workspace=other, name="F", kind="bank")
    assert api(users[0]).patch(u(ws, "accounts/%d/" % foreign.pk), {"name": "Hijack"}, format="json").status_code == 404


# ── workspace settings ──
def test_owner_edits_workspace_details_and_the_tax_id_is_not_audited_in_clear(ws, users, api):
    c = api(users[0])
    r = c.patch(u(ws), {"name": "Jessie Ibrahim", "tax_id": "1234567890-0001", "taxpayer_type": "company"}, format="json")
    assert r.status_code == 200 and r.json()["name"] == "Jessie Ibrahim" and r.json()["tax_id"] == "1234567890-0001"
    assert "1234567890" not in json.dumps(c.get(u(ws, "audit/")).json())
    assert api(users[1]).get(u(ws)).json()["tax_id"] == ""  # the accountant's view does not carry the owner's tax ID
    assert c.patch(u(ws), {"taxpayer_type": "trust"}, format="json").status_code == 400
    assert c.patch(u(ws), {"name": "  "}, format="json").status_code == 400
    assert api(users[1]).patch(u(ws), {"name": "Mine now"}, format="json").status_code == 403


# ── export ──
def test_export_json_and_csv_and_formula_cells_are_defused(ws, accounts, users, api):
    mk(ws, accounts["gtb"], "bank_in", "2026-11-01", fiat_amount=D("-1000.00"), description="=HYPERLINK(\"http://evil\")")
    mk(ws, accounts["gtb"], "bank_out", "2026-11-02", fiat_amount=D("5.00"), description="Rent")
    c = api(users[0])
    j = c.get(u(ws, "export/"))
    assert j.status_code == 200 and "attachment" in j["Content-Disposition"]
    data = json.loads(j.content)
    assert len(data["transactions"]) == 2 and data["workspace"]["name"] == "Jessie I." and data["audit"]
    r = c.get(u(ws, "export/") + "?type=csv")
    rows = list(csv.reader(io.StringIO(r.content.decode())))
    assert r["Content-Type"].startswith("text/csv") and rows[0][0] == "id" and len(rows) == 3
    assert any(cell.startswith("'=HYPERLINK") for row in rows for cell in row)
    assert not any(cell.startswith("=") for row in rows for cell in row)
    assert any(cell == "-1000.00" for row in rows for cell in row)  # real negative numbers are left alone


def test_export_is_owner_only_and_needs_a_fresh_password(ws, users, api):
    assert api(users[1]).get(u(ws, "export/")).status_code == 403
    assert api(users[0], fresh=False).get(u(ws, "export/")).json()["code"] == "reauth"
    assert api(users[2]).get(u(ws, "export/")).status_code == 404


def test_exports_are_recorded(ws, users, api):
    api(users[0]).get(u(ws, "export/"))
    assert "Exported the workspace data" in json.dumps(api(users[0]).get(u(ws, "audit/")).json())


# ── data requests, rates, health ──
def test_a_person_can_make_and_list_data_requests(users, api):
    c = api(users[0])
    r = c.post("/api/privacy/requests/", {"kind": "erasure", "detail": "Please delete my account."}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "open" and r.json()["kind_label"] == "Delete my data"
    assert [x["kind"] for x in c.get("/api/privacy/requests/").json()] == ["erasure"]
    assert api(users[1]).get("/api/privacy/requests/").json() == []  # nobody else's
    assert c.post("/api/privacy/requests/", {"kind": "sell"}, format="json").status_code == 400


def test_data_requests_survive_the_account(users):
    DataRequest.objects.create(user=users[2], username="stranger", kind="erasure")
    users[2].delete()
    r = DataRequest.objects.get()
    assert r.user is None and r.username == "stranger"


def test_too_many_open_requests_are_refused(users, api):
    c = api(users[0])
    for _ in range(10):
        assert c.post("/api/privacy/requests/", {"kind": "access"}, format="json").status_code == 201
    assert c.post("/api/privacy/requests/", {"kind": "access"}, format="json").status_code == 429


def test_rate_coverage_and_health(users, rates, api):
    d = api(users[0]).get("/api/rates/summary/").json()
    assert d["count"] == 5 and d["first"] == "2026-01-05" and d["last"] == "2026-11-08" and d["substitutes"] == 0
    from django.test import Client
    h = Client().get("/api/health/")
    assert h.status_code == 200 and h.json() == {"ok": True}
