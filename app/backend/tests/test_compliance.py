"""Controls added for the company's legal duties: rate changes are recorded and cannot rewrite an approved pack,
books are kept for the tax period and then flagged, a person's details can be erased, and breaches are recorded
against the 72-hour clock."""
from datetime import date, timedelta
from decimal import Decimal as D
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone

from ledger import audit, retention
from ledger.models import (BreachRecord, DataRequest, Invitation, Membership, NafemRate, Profile, RateChange, SecurityEvent,
                           SignOff, Transaction, VerificationCode, Workspace)
from .conftest import mk


@pytest.fixture
def staff(users):
    s = users[2]
    s.is_staff = True
    s.save()
    return s


# ── NAFEM rates ──
def test_rate_loads_are_recorded_and_unchanged_rows_are_not(db, staff, api):
    c = api(staff)
    assert c.post("/api/rates/", {"rates": [{"on": "2026-11-27", "naira_per_usd": "1500.25", "source": "CBN"}]}, format="json").json() == {"loaded": 1, "changed": 0, "unchanged": 0}
    assert c.post("/api/rates/", {"rates": [{"on": "2026-11-27", "naira_per_usd": "1500.25", "source": "CBN"}]}, format="json").json() == {"loaded": 1, "changed": 0, "unchanged": 1}
    assert c.post("/api/rates/", {"rates": [{"on": "2026-11-27", "naira_per_usd": "1501", "source": "CBN corrected"}]}, format="json").json() == {"loaded": 1, "changed": 1, "unchanged": 0}
    log = list(RateChange.objects.order_by("id"))
    assert [(x.old_rate, x.new_rate) for x in log] == [(None, D("1500.25")), (D("1500.25"), D("1501"))]
    assert log[1].old_source == "CBN" and log[1].new_source == "CBN corrected" and log[1].by_username == staff.username


def test_rate_change_log_is_append_only(db, staff):
    x = RateChange.objects.create(on=date(2026, 1, 1), new_rate=D("1"), new_source="s", by_username="s")
    with pytest.raises(PermissionError):
        x.save()
    with pytest.raises(PermissionError):
        x.delete()
    with pytest.raises(PermissionError):
        RateChange.objects.all().delete()
    with pytest.raises(PermissionError):
        RateChange.objects.update(new_rate=D("2"))


def test_rates_a_locked_pack_relies_on_cannot_change(ws, accounts, rates, users, staff, api):
    mk(ws, accounts["bin"], "buy", "2026-11-01", asset="USDT", units=D("10"), fiat_amount=D("18120"))
    SignOff.objects.create(workspace=ws, prepared_by=users[0], approved_by=users[1], locked=True)
    r = api(staff).post("/api/rates/", {"rates": [{"on": "2026-11-01", "naira_per_usd": "1900", "source": "edit"}]}, format="json")
    assert r.status_code == 409 and r.json()["code"] == "locked" and "2026-11-01" in r.json()["error"]
    assert NafemRate.objects.get(on=date(2026, 11, 1)).naira_per_usd == D("1812")
    assert not RateChange.objects.exists()
    # a new date, and an unchanged one, are fine
    ok = api(staff).post("/api/rates/", {"rates": [{"on": "2026-11-02", "naira_per_usd": "1813", "source": "CBN"},
                                                   {"on": "2026-11-01", "naira_per_usd": "1812", "source": "test table"}]}, format="json")
    assert ok.json() == {"loaded": 2, "changed": 0, "unchanged": 1}


def test_rate_loads_need_a_fresh_password_and_staff_two_factor(db, staff, api, settings):
    body = {"rates": [{"on": "2026-11-27", "naira_per_usd": "1500", "source": "CBN"}]}
    assert api(staff, fresh=False).post("/api/rates/", body, format="json").json()["code"] == "reauth"
    settings.REQUIRE_MFA_FOR_STAFF = True
    r = api(staff).post("/api/rates/", body, format="json")
    assert r.status_code == 409 and r.json()["code"] == "required"
    Profile.objects.update_or_create(user=staff, defaults={"mfa_secret": "JBSWY3DPEHPK3PXP", "mfa_enabled_at": timezone.now()})
    assert api(staff).post("/api/rates/", body, format="json").status_code == 200


def test_rate_rows_must_be_objects_with_real_booleans(db, staff, api):
    assert api(staff).post("/api/rates/", {"rates": ["2026-11-27"]}, format="json").status_code == 400
    r = api(staff).post("/api/rates/", {"rates": [{"on": "2026-11-27", "naira_per_usd": "1500", "is_substitute": "false"}]}, format="json")
    assert r.status_code == 400


# ── retention ──
def test_books_are_kept_six_years_after_the_year_of_assessment(ws, accounts):
    mk(ws, accounts["bin"], "buy", "2026-03-01", asset="USDT", units=D("1"), fiat_amount=D("1500"))
    mk(ws, accounts["bin"], "buy", "2027-12-31", asset="USDT", units=D("1"), fiat_amount=D("1500"))
    assert retention.retention_until(ws) == date(2034, 12, 31)


def test_retention_states(ws, accounts, users):
    mk(ws, accounts["bin"], "buy", "2026-03-01", asset="USDT", units=D("1"), fiat_amount=D("1500"))
    assert retention.retention_status(ws, date(2033, 12, 31))["state"] == "keep"
    assert retention.retention_status(ws, date(2034, 1, 1))["state"] == "in_use"  # members still active
    Membership.objects.filter(workspace=ws).update(revoked=True)
    assert retention.retention_status(ws, date(2034, 1, 1))["state"] == "due"
    assert [s["workspace"] for s in retention.due_for_destruction(date(2034, 1, 1))] == [ws.pk]
    ws.legal_hold, ws.legal_hold_reason = True, "NRS desk audit 2034"
    ws.save()
    assert retention.retention_status(ws, date(2034, 1, 1))["state"] == "hold"
    assert retention.due_for_destruction(date(2034, 1, 1)) == []


def test_legal_hold_needs_a_reason_in_the_database(ws):
    from django.db import IntegrityError
    ws.legal_hold = True
    with pytest.raises(IntegrityError):
        ws.save()


def test_staff_place_and_lift_a_legal_hold_with_an_audit_entry(ws, staff, users, api):
    url = "/api/staff/workspaces/%d/legal-hold/" % ws.pk
    assert api(users[0]).post(url, {"hold": True, "reason": "x"}, format="json").status_code == 403
    assert api(staff).post(url, {"hold": True}, format="json").status_code == 400
    r = api(staff).post(url, {"hold": True, "reason": "NRS audit"}, format="json")
    assert r.status_code == 200 and r.json()["state"] == "hold"
    assert api(staff).post(url, {"hold": False}, format="json").json()["state"] == "keep"
    actions = [e.action for e in ws.audit.order_by("seq")]
    assert actions[-2:] == ["Placed a legal hold on the books", "Lifted the legal hold on the books"]
    assert audit.verify(ws)["intact"]


def test_retention_report_command_lists_only_what_is_due(ws, accounts, users):
    mk(ws, accounts["bin"], "buy", "2010-03-01", asset="USDT", units=D("1"), fiat_amount=D("1500"))
    out = StringIO()
    call_command("retention_report", stdout=out)
    assert "0 workspace(s) due" in out.getvalue()  # members still active
    Membership.objects.filter(workspace=ws).update(revoked=True)
    out = StringIO()
    call_command("retention_report", stdout=out)
    assert "1 workspace(s) due" in out.getvalue() and '"state": "due"' in out.getvalue()
    assert Workspace.objects.filter(pk=ws.pk).exists()  # it never deletes


# ── erasure ──
def _erasure_request(user):
    return DataRequest.objects.create(user=user, username=user.username, kind="erasure", detail="Please delete my data")


def test_erasing_a_person_removes_what_identifies_them_and_keeps_the_books(ws, accounts, users):
    _, adaeze, _ = users
    adaeze.email, adaeze.first_name = "Adaeze@Example.com", "Adaeze"
    adaeze.save()
    Profile.objects.create(user=adaeze, phone="+2348012345678", phone_verified_at=timezone.now(), mfa_secret="JBSWY3DPEHPK3PXP",
                           mfa_enabled_at=timezone.now(), recovery_hashes=["a", "b"], email_verified_for="adaeze@example.com")
    SecurityEvent.objects.create(user=adaeze, username="adaeze", kind="login_ok", ip="102.89.1.1")
    VerificationCode.objects.create(user=adaeze, channel="email", target="adaeze@example.com", code_hash="x", expires_at=timezone.now())
    other = Workspace.objects.create(name="Other")
    Invitation.objects.create(workspace=other, email="adaeze@example.com", invited_by=users[0], expires_at=timezone.now() + timedelta(days=3))
    t = mk(ws, accounts["bin"], "buy", "2026-03-01", asset="USDT", units=D("1"), fiat_amount=D("1500"))
    audit.append(ws, adaeze, "Confirmed the tax rules")
    req = _erasure_request(adaeze)

    plan = retention.erase_person(adaeze, req)

    adaeze.refresh_from_db()
    assert adaeze.username == "erased-%d" % adaeze.pk and adaeze.email == "" and adaeze.first_name == ""
    assert not adaeze.is_active and not adaeze.has_usable_password()
    p = Profile.objects.get(user=adaeze)
    assert p.phone == "" and p.mfa_secret == "" and p.recovery_hashes == [] and p.email_verified_for == ""
    assert not SecurityEvent.objects.filter(user=adaeze).exists() and not VerificationCode.objects.filter(user=adaeze).exists()
    inv = Invitation.objects.get(workspace=other)
    assert inv.status == "cancelled" and inv.email == "erased@invalid"
    assert Membership.objects.get(workspace=ws, user=adaeze).revoked
    assert Transaction.objects.filter(pk=t.pk).exists()  # the books stay under the tax duty
    last = ws.audit.order_by("-seq").first()
    assert last.action.startswith("A member's account was closed") and last.actor == "system"
    assert audit.verify(ws)["intact"]
    req.refresh_from_db()
    assert req.status == "done" and req.closed_at and req.username == adaeze.username and "s.31(5)" in req.response
    assert plan["workspaces_kept"][0]["retain_until"] == "2033-12-31"
    # running it again changes nothing that matters and does not fail
    retention.erase_person(adaeze)


def test_erase_command_shows_a_plan_first_and_changes_nothing(ws, users):
    _, adaeze, _ = users
    req = _erasure_request(adaeze)
    out = StringIO()
    call_command("erase_person", "--username", "adaeze", "--request", str(req.pk), stdout=out)
    assert "Nothing changed" in out.getvalue()
    adaeze.refresh_from_db()
    assert adaeze.username == "adaeze" and adaeze.is_active
    call_command("erase_person", "--username", "adaeze", "--request", str(req.pk), "--yes", stdout=StringIO())
    adaeze.refresh_from_db()
    assert adaeze.username.startswith("erased-")


def test_staff_erase_through_the_api(ws, users, staff, api):
    _, adaeze, _ = users
    req = _erasure_request(adaeze)
    url = "/api/staff/data-requests/%d/erase/" % req.pk
    assert api(users[0]).get(url).status_code == 403
    assert api(staff).get(url).json()["username"] == "adaeze"
    assert api(staff).post(url, {}, format="json").status_code == 400
    assert api(staff, fresh=False).post(url, {"confirm": True}, format="json").json()["code"] == "reauth"
    r = api(staff).post(url, {"confirm": True}, format="json")
    assert r.status_code == 200 and r.json()["request"]["status"] == "done"
    assert api(staff).post(url, {"confirm": True}, format="json").status_code == 409


def test_staff_cannot_erase_themselves_or_close_an_erasure_without_erasing(db, users, staff, api):
    own = _erasure_request(staff)
    assert api(staff).post("/api/staff/data-requests/%d/erase/" % own.pk, {"confirm": True}, format="json").json()["code"] == "same_person"
    req = _erasure_request(users[1])
    r = api(staff).post("/api/staff/data-requests/%d/reply/" % req.pk, {"status": "done", "response": "Done"}, format="json")
    assert r.status_code == 400
    r = api(staff).post("/api/staff/data-requests/%d/reply/" % req.pk, {"status": "declined", "response": "We could not confirm who you are."}, format="json")
    assert r.json()["status"] == "declined"


# ── requests about personal data ──
def test_requests_get_a_reply_date_and_staff_see_what_is_overdue(db, users, staff, api, settings):
    r = api(users[0]).post("/api/privacy/requests/", {"kind": "access"}, format="json").json()
    assert r["due_on"] == (timezone.localdate() + timedelta(days=30)).isoformat()
    settings.DATA_REQUEST_REPLY_DAYS = 14
    late = DataRequest.objects.create(user=users[1], username="adaeze", kind="access", due_on=timezone.localdate() - timedelta(days=1))
    rows = {x["id"]: x for x in api(staff).get("/api/staff/data-requests/?status=open").json()}
    assert rows[late.pk]["overdue"] is True and rows[r["id"]]["overdue"] is False
    assert api(users[0]).get("/api/staff/data-requests/").status_code == 403


# ── breaches ──
def _breach(**kw):
    d = {"title": "Laptop with an export stolen", "aware_at": (timezone.now() - timedelta(hours=1)).isoformat(),
         "what_happened": "A staff laptop holding one workspace export was stolen.", "risk": "risk"}
    d.update(kw)
    return d


def test_breach_record_tracks_the_72_hour_clock(db, users, staff, api):
    assert api(users[0]).get("/api/staff/breaches/").status_code == 403
    r = api(staff).post("/api/staff/breaches/", _breach(), format="json")
    assert r.status_code == 201
    b = r.json()
    assert b["owed"] == {"tell_ndpc": True, "tell_people": False, "ndpc_overdue": False}
    due = BreachRecord.objects.get(pk=b["id"]).ndpc_due_at
    assert due == BreachRecord.objects.get(pk=b["id"]).aware_at + timedelta(hours=72)
    # it cannot be closed before the Commission is told
    url = "/api/staff/breaches/%d/" % b["id"]
    assert api(staff).patch(url, {"closed_at": timezone.now().isoformat()}, format="json").json()["code"] == "blocked"
    r = api(staff).patch(url, {"ndpc_notified_at": timezone.now().isoformat(), "ndpc_reference": "NDPC/BR/1"}, format="json")
    assert r.json()["owed"]["tell_ndpc"] is False
    assert api(staff).patch(url, {"closed_at": timezone.now().isoformat()}, format="json").status_code == 200


def test_unreported_breach_needs_a_reason_and_late_reports_need_one_too(db, staff, api):
    assert api(staff).post("/api/staff/breaches/", _breach(risk="unlikely"), format="json").status_code == 400
    ok = api(staff).post("/api/staff/breaches/", _breach(risk="unlikely", risk_reason="The file was encrypted and the key was not on the laptop."), format="json")
    assert ok.status_code == 201 and ok.json()["owed"]["tell_ndpc"] is False
    old = (timezone.now() - timedelta(hours=100)).isoformat()
    late = api(staff).post("/api/staff/breaches/", _breach(aware_at=old, ndpc_notified_at=timezone.now().isoformat()), format="json")
    assert late.status_code == 400 and "late_reason" in late.json()["error"]
    assert api(staff).post("/api/staff/breaches/", _breach(aware_at=old, ndpc_notified_at=timezone.now().isoformat(), late_reason="The processor told us on day four."), format="json").status_code == 201


def test_high_risk_breach_needs_the_people_told_before_closing(db, staff, api):
    b = api(staff).post("/api/staff/breaches/", _breach(risk="high", ndpc_notified_at=timezone.now().isoformat()), format="json").json()
    assert b["owed"]["tell_people"] is True
    url = "/api/staff/breaches/%d/" % b["id"]
    assert api(staff).patch(url, {"closed_at": timezone.now().isoformat()}, format="json").json()["code"] == "blocked"
    api(staff).patch(url, {"people_notified_at": timezone.now().isoformat()}, format="json")
    assert api(staff).patch(url, {"closed_at": timezone.now().isoformat()}, format="json").status_code == 200


def test_breach_dates_cannot_be_in_the_future_or_out_of_order(db, staff, api):
    future = (timezone.now() + timedelta(days=1)).isoformat()
    assert api(staff).post("/api/staff/breaches/", _breach(aware_at=future), format="json").status_code == 400
    aware = timezone.now() - timedelta(hours=2)
    r = api(staff).post("/api/staff/breaches/", _breach(aware_at=aware.isoformat(), ndpc_notified_at=(aware - timedelta(hours=1)).isoformat()), format="json")
    assert r.status_code == 400


def test_breach_status_command_fails_when_a_report_is_overdue(db, staff):
    out = StringIO()
    call_command("breach_status", stdout=out)
    assert "No open breaches" in out.getvalue()
    BreachRecord.objects.create(title="Old", aware_at=timezone.now() - timedelta(hours=80), what_happened="x", risk="risk")
    out = StringIO()
    with pytest.raises(SystemExit) as e:
        call_command("breach_status", stdout=out)
    assert e.value.code == 1 and "OVERDUE" in out.getvalue()


def test_breach_database_rules(db):
    from django.db import IntegrityError, transaction
    now = timezone.now()
    with pytest.raises(IntegrityError), transaction.atomic():
        BreachRecord.objects.create(title="x", aware_at=now, what_happened="x", risk="risk", closed_at=now)
    with pytest.raises(IntegrityError), transaction.atomic():
        BreachRecord.objects.create(title="x", aware_at=now, what_happened="x", risk="unlikely")


# ── security history retention ──
def test_security_history_follows_the_configured_period(db, users, settings):
    old = SecurityEvent.objects.create(user=users[0], username="jessie", kind="login_ok")
    SecurityEvent.objects.filter(pk=old.pk).update(at=timezone.now() - timedelta(days=400))
    settings.SECURITY_LOG_DAYS = 731
    call_command("prune_security_events", stdout=StringIO())
    assert SecurityEvent.objects.filter(pk=old.pk).exists()
    settings.SECURITY_LOG_DAYS = 366
    call_command("prune_security_events", stdout=StringIO())
    assert not SecurityEvent.objects.filter(pk=old.pk).exists()
