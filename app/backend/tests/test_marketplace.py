"""Accountant marketplace: what a profile may show, how figures are worked out, and the booking and review rules."""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.utils import timezone

from ledger.models import AuditEntry, Membership, Workspace
from marketplace import services as s
from marketplace.models import AdvisorProfile, Credential, Engagement, Firm, Review

U = get_user_model()


def _user(name, **kw):
    return U.objects.create_user(name, password="correct-horse-battery-9", **kw)


@pytest.fixture
def staff(db):
    return _user("checker", is_staff=True)


@pytest.fixture
def advisor(db, staff):
    u = _user("amaka", first_name="Amaka", last_name="Obi")
    firm = Firm.objects.create(name="Obi & Partners", state="LA", created_by=u)
    p = AdvisorProfile.objects.create(user=u, firm=firm, display_name="Amaka Obi", state="LA", remote=True,
                                      services=["bookkeeping", "tax_filing", "audit", "crypto_p2p"], client_types=["trader", "business"],
                                      capacity=3, last_seen_at=timezone.now(), published=True, publish_consent_at=timezone.now(),
                                      fee_from_ngn=100000, fee_to_ngn=300000)
    Credential.objects.create(profile=p, body="ICAN", title="FCA", member_number="ICAN-123", status="verified", checked_by=staff, checked_at=timezone.now())
    return p


@pytest.fixture
def client_ws(db):
    owner = _user("tunde", first_name="Tunde", last_name="Bello")
    w = Workspace.objects.create(name="Tunde's trading", profile="trader")
    Membership.objects.create(workspace=w, user=owner, role="owner")
    return w, owner


def _req(ws, owner, advisor, service="bookkeeping", **kw):
    return s.request_engagement(ws, owner, advisor.pk, service, "Please help", True, timezone.localdate() + timedelta(days=180), **kw)


# ── what a profile may show ──
def test_unchecked_profile_is_not_listed(advisor):
    advisor.credentials.update(status="pending")
    assert not s.listed(advisor)
    assert s.search() == []


def test_check_older_than_a_year_stops_counting(advisor):
    advisor.credentials.update(checked_at=timezone.now() - timedelta(days=366))
    assert not s.listed(AdvisorProfile.objects.get(pk=advisor.pk))


def test_audit_needs_checked_frc_listing_and_filing_needs_citn(advisor, staff):
    p = AdvisorProfile.objects.get(pk=advisor.pk)
    assert not s.can_offer(p, "audit")
    assert not s.can_offer(p, "tax_filing")
    assert s.can_offer(p, "bookkeeping")
    p.firm.frc_register_number, p.firm.frc_checked_at = "FRC/AF/2026/0001", timezone.now()
    p.firm.save()
    Credential.objects.create(profile=p, body="CITN", title="ACTI", member_number="CITN-9", status="verified", checked_by=staff, checked_at=timezone.now())
    p = AdvisorProfile.objects.get(pk=advisor.pk)
    assert s.can_offer(p, "audit") and s.can_offer(p, "tax_filing")


def test_titles_limited_to_what_the_body_awards(advisor):
    with pytest.raises(s.Refused):
        s.add_credential(advisor, "ANAN", "ANAN-1", "FCA")
    c = s.add_credential(advisor, "ANAN", "ANAN-1", "fcna")
    assert c.title == "FCNA" and c.status == "pending"


def test_publishing_needs_ticked_consent(advisor):
    advisor.published = False
    advisor.save()
    with pytest.raises(s.Refused):
        s.publish(advisor, None)
    with pytest.raises(s.Refused):
        s.publish(advisor, "yes")
    s.publish(advisor, True)
    assert advisor.published and advisor.publish_consent_at


def test_database_refuses_published_without_consent(db):
    u = _user("x")
    with pytest.raises(IntegrityError):
        AdvisorProfile.objects.create(user=u, display_name="X", published=True)


# ── status ──
def test_status_from_what_happened(advisor, client_ws):
    now = timezone.now()
    assert s.availability(advisor, now) == "available"
    assert s.availability(advisor, now, open_count=2) == "few_slots"
    assert s.availability(advisor, now, open_count=3) == "booked"
    advisor.away = True
    assert s.availability(advisor, now) == "away"
    advisor.away, advisor.away_until = True, now.date() - timedelta(days=1)
    assert s.availability(advisor, now) == "available"  # the away date has passed
    advisor.away = False
    advisor.last_seen_at = now - timedelta(days=31)
    assert s.availability(advisor, now) == "inactive"


def test_inactive_left_out_of_search(advisor):
    AdvisorProfile.objects.filter(pk=advisor.pk).update(last_seen_at=timezone.now() - timedelta(days=40))
    assert s.search() == []


def test_activity_is_coarse_and_can_be_hidden(advisor):
    assert s.activity(advisor) == "Active today"
    advisor.last_seen_at = timezone.now() - timedelta(days=3)
    assert s.activity(advisor) == "Active this week"
    advisor.show_activity = False
    assert s.activity(advisor) is None


# ── response time ──
def test_response_time_needs_five_requests_and_counts_ignored_ones(advisor, client_ws):
    ws, owner = client_ws
    now = timezone.now()
    for i in range(4):
        Engagement.objects.create(workspace=ws, requested_by=owner, advisor=advisor, service="bookkeeping", share_consent_at=now,
                                  access_ends=now.date() + timedelta(days=30), status="declined", responded_at=now, expires_at=now + timedelta(days=7))
    Engagement.objects.filter(advisor=advisor).update(created_at=now - timedelta(hours=2))
    assert s.response_stats(advisor, now)["median_hours"] is None
    e = Engagement.objects.create(workspace=ws, requested_by=owner, advisor=advisor, service="bookkeeping", share_consent_at=now,
                                  access_ends=now.date() + timedelta(days=30), expires_at=now - timedelta(hours=1))
    Engagement.objects.filter(pk=e.pk).update(created_at=now - timedelta(days=7, hours=1))
    st = s.response_stats(advisor, now)
    assert st["requests"] == 5 and st["median_hours"] == 2.0 and st["within_48h_pct"] == 80


# ── booking ──
def test_request_needs_ticked_share_consent(advisor, client_ws):
    ws, owner = client_ws
    with pytest.raises(s.Refused):
        s.request_engagement(ws, owner, advisor.pk, "bookkeeping", "", False, timezone.localdate() + timedelta(days=30))


def test_cannot_request_a_service_held_back(advisor, client_ws):
    ws, owner = client_ws
    with pytest.raises(s.Refused):
        _req(ws, owner, advisor, service="audit")


def test_accept_gives_access_and_logs_it(advisor, client_ws):
    ws, owner = client_ws
    e = _req(ws, owner, advisor)
    assert not Membership.objects.filter(workspace=ws, user=advisor.user).exists()  # nothing shared before acceptance
    s.accept(advisor.user, e.pk)
    m = Membership.objects.get(workspace=ws, user=advisor.user)
    assert m.role == "accountant" and m.access_ends == e.access_ends
    assert AuditEntry.objects.filter(workspace=ws, action__contains="accepted the request").exists()


def test_another_accountant_cannot_answer(advisor, client_ws):
    ws, owner = client_ws
    e = _req(ws, owner, advisor)
    other = _user("intruder")
    AdvisorProfile.objects.create(user=other, display_name="Other")
    with pytest.raises(s.Refused):
        s.accept(other, e.pk)


def test_booked_to_capacity_refuses_new_requests(advisor, client_ws, db):
    for i in range(3):
        w = Workspace.objects.create(name="c%d" % i)
        o = _user("c%d" % i)
        Membership.objects.create(workspace=w, user=o, role="owner")
        s.accept(advisor.user, _req(w, o, advisor).pk)
    ws, owner = client_ws
    assert s.availability(advisor) == "booked"
    with pytest.raises(s.Refused) as err:
        _req(ws, owner, advisor)
    assert err.value.code == "blocked"


def test_finish_ends_access_and_opens_review(advisor, client_ws):
    ws, owner = client_ws
    e = s.accept(advisor.user, _req(ws, owner, advisor).pk)
    s.complete(ws, owner, e.pk)
    assert Membership.objects.get(workspace=ws, user=advisor.user).revoked
    r = s.write_review(ws, owner, e.pk, 5, "Clear and quick", communication=5)
    assert r.rating == 5
    with pytest.raises(s.Refused):
        s.write_review(ws, owner, e.pk, 4)  # one review per booking


def test_no_review_before_work_is_finished(advisor, client_ws):
    ws, owner = client_ws
    e = s.accept(advisor.user, _req(ws, owner, advisor).pk)
    with pytest.raises(s.Refused):
        s.write_review(ws, owner, e.pk, 1)


def test_rating_shows_after_three_reviews_and_hiding_needs_a_reason(advisor, client_ws, staff, db):
    rs = []
    for i in range(3):
        w = Workspace.objects.create(name="r%d" % i)
        o = _user("r%d" % i, first_name="Ngozi", last_name="Eze")
        Membership.objects.create(workspace=w, user=o, role="owner")
        e = s.accept(advisor.user, _req(w, o, advisor).pk)
        s.complete(w, o, e.pk)
        rs.append(s.write_review(w, o, e.pk, [5, 4, 1][i]))
        if i == 1:
            assert s.rating_stats(advisor)["average"] is None
    assert s.rating_stats(advisor)["average"] == 3.3  # the 1-star review counts like the others
    with pytest.raises(s.Refused):
        s.hide_review(staff, rs[2].pk, "")
    s.hide_review(staff, rs[2].pk, "Names a third party")
    assert s.rating_stats(advisor)["count"] == 2
    assert s.reviewer_name(rs[0].author) == "Ngozi E."


def test_only_staff_check_and_hide(advisor):
    c = advisor.credentials.first()
    with pytest.raises(s.Refused):
        s.check_credential(advisor.user, c, True, "self")


# ── ranking ──
def test_ranking_prefers_fit_and_explains_itself(advisor, staff):
    u = _user("bola")
    p2 = AdvisorProfile.objects.create(user=u, display_name="Bola A.", state="FC", remote=False, services=["bookkeeping"], client_types=["personal"],
                                       capacity=10, last_seen_at=timezone.now(), published=True, publish_consent_at=timezone.now())
    Credential.objects.create(profile=p2, body="ANAN", title="CNA", member_number="A-1", status="verified", checked_by=staff, checked_at=timezone.now())
    rows = s.search(service="bookkeeping", client_type="trader", state="LA")
    assert [r[1].pk for r in rows] == [advisor.pk]  # Bola works in person in Abuja only
    rows = s.search(service="bookkeeping", client_type="trader")
    assert rows[0][1].pk == advisor.pk and "Works with clients like you (trader or p2p merchant)" in rows[0][3]


# ── API ──
def test_api_search_profile_request_flow(advisor, client_ws, api):
    ws, owner = client_ws
    c = api(owner)
    r = c.get("/api/marketplace/advisors/?service=bookkeeping&client_type=trader")
    assert r.status_code == 200 and r.json()["count"] == 1
    card = r.json()["results"][0]
    assert card["status"] == "available" and card["rating"]["average"] is None
    assert [x["code"] for x in card["services"]] == ["bookkeeping", "crypto_p2p"]  # audit and filing held back
    assert "member_number" not in card["credentials"][0]
    d = c.get("/api/marketplace/advisors/%d/" % advisor.pk).json()
    assert d["reviews"] == []
    body = {"advisor": advisor.pk, "service": "bookkeeping", "share_consent": True, "access_ends": str(timezone.localdate() + timedelta(days=90))}
    r = c.post("/api/workspaces/%d/marketplace/requests/" % ws.pk, body, format="json")
    assert r.status_code == 201, r.json()
    eid = r.json()["id"]
    a = api(advisor.user)
    inbox = a.get("/api/marketplace/me/requests/").json()
    assert inbox[0]["client"]["requested_by"] == "Tunde B." and "email" not in str(inbox[0])
    assert a.post("/api/marketplace/me/requests/%d/accept/" % eid).status_code == 200
    assert c.post("/api/workspaces/%d/marketplace/requests/%d/finish/" % (ws.pk, eid), {}, format="json").status_code == 200
    r = c.post("/api/workspaces/%d/marketplace/requests/%d/review/" % (ws.pk, eid), {"rating": 4, "comment": "Good"}, format="json")
    assert r.status_code == 200 and r.json()["review"]["rating"] == 4


def test_api_request_needs_owner_and_fresh_password(advisor, client_ws, api):
    ws, owner = client_ws
    body = {"advisor": advisor.pk, "service": "bookkeeping", "share_consent": True, "access_ends": str(timezone.localdate() + timedelta(days=90))}
    assert api(owner, fresh=False).post("/api/workspaces/%d/marketplace/requests/" % ws.pk, body, format="json").status_code == 403
    stranger = _user("nosy")
    assert api(stranger).post("/api/workspaces/%d/marketplace/requests/" % ws.pk, body, format="json").status_code == 404


def test_api_staff_area_hidden_from_others(advisor, api, staff):
    assert api(advisor.user).get("/api/marketplace/staff/checks/").status_code == 404
    assert api(staff).get("/api/marketplace/staff/checks/").status_code == 200


def test_api_profile_setup(api, db):
    u = _user("newbie")
    c = api(u)
    assert c.get("/api/marketplace/me/").json() == {"profile": None}
    r = c.post("/api/marketplace/me/", {"display_name": "New Accountant", "services": ["bookkeeping"], "capacity": 5,
                                        "firm": {"name": "New & Co", "state": "LA"}}, format="json")
    assert r.status_code == 201 and r.json()["profile"]["listed"] is False
    assert c.patch("/api/marketplace/me/", {"capacity": 0}, format="json").status_code == 400
    assert c.post("/api/marketplace/me/publish/", {"consent": True}, format="json").json()["profile"]["published"] is True
