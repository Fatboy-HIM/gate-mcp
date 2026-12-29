"""Marketplace API. Search and profiles are open to anyone signed in; booking is for a workspace owner; the accountant's
own area is for the person whose profile it is; checking qualifications and hiding reviews is for Cee Ledger staff."""
from datetime import timedelta

from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from ledger import security
from ledger.reference import STATE_CHOICES, STATES
from ledger.services import Refused
from ledger.views import handled
from ledger.views_more import _parse_end, owner_member

from . import services as s
from .models import AdvisorProfile, Credential, Engagement, Firm, Review, ReviewReport
from .reference import BODIES, BODY_LABEL, CLIENT_TYPE_LABEL, CLIENT_TYPES, LANGUAGE_LABEL, LANGUAGES, SERVICE_LABEL, SERVICES, TITLES

STATE_NAME = dict(STATE_CHOICES)


def _codes(values, allowed, name):
    if not isinstance(values, list) or any(v not in allowed for v in values):
        raise Refused("%s has a choice that is not on the list." % name, "invalid")
    return list(dict.fromkeys(values))


def _cred_json(c, public=True):
    d = {"id": c.pk, "body": c.body, "body_name": c.other_body_name or BODY_LABEL.get(c.body, c.body), "title": c.title,
         "year_admitted": c.year_admitted, "checked_at": c.checked_at}
    if not public:
        d.update({"member_number": c.member_number, "status": c.status, "status_label": c.get_status_display(), "check_note": c.check_note})
    return d


def _firm_json(f, now=None):
    if f is None:
        return None
    now = now or timezone.now()
    checked = bool(f.frc_register_number and f.frc_checked_at and f.frc_checked_at >= now - timedelta(days=365))
    return {"id": f.pk, "name": f.name, "state": f.state, "state_name": STATE_NAME.get(f.state, ""), "city": f.city, "website": f.website,
            "about": f.about, "frc_listed": checked, "frc_checked_at": f.frc_checked_at if checked else None}


def _card(p, status=None, why=None, creds=None, offered=None, now=None):
    now = now or timezone.now()
    creds = s.live_credentials(p, now) if creds is None else creds
    offered = [c for c in p.services if s.can_offer(p, c, creds, now)] if offered is None else offered
    status = status or s.availability(p, now)
    return {
        "id": p.pk, "display_name": p.display_name, "headline": p.headline, "firm": _firm_json(p.firm, now),
        "state": p.state, "state_name": STATE_NAME.get(p.state, ""), "remote": p.remote, "years_experience": p.years_experience,
        "languages": s.language_names(p.languages),
        "services": [{"code": c, "label": SERVICE_LABEL[c]} for c in offered],
        "client_types": [{"code": c, "label": CLIENT_TYPE_LABEL[c]} for c in p.client_types if c in CLIENT_TYPE_LABEL],
        "fee_from_ngn": p.fee_from_ngn, "fee_to_ngn": p.fee_to_ngn,
        "status": status, "status_label": s.AVAILABILITY_LABEL[status], "activity": s.activity(p, now),
        "response": s.response_stats(p, now), "rating": s.rating_stats(p),
        "credentials": [_cred_json(c) for c in creds],
        "why": why or [],
    }


def _review_json(r):
    e = r.engagement
    return {"id": r.pk, "rating": r.rating, "communication": r.communication, "expertise": r.expertise, "value": r.value,
            "comment": r.comment, "author_name": s.reviewer_name(r.author), "service_label": SERVICE_LABEL.get(e.service, e.service),
            "verified_booking": True, "created_at": r.created_at, "reply": r.reply, "reply_at": r.reply_at}


def _engagement_json(e, side):
    d = {"id": e.pk, "service": e.service, "service_label": SERVICE_LABEL.get(e.service, e.service), "status": e.status,
         "status_label": e.get_status_display(), "message": e.message, "access_ends": e.access_ends, "created_at": e.created_at,
         "expires_at": e.expires_at, "responded_at": e.responded_at, "completed_at": e.completed_at, "decline_reason": e.decline_reason}
    if side == "client":
        d["advisor"] = {"id": e.advisor_id, "display_name": e.advisor.display_name, "firm": e.advisor.firm.name if e.advisor.firm else ""}
        r = getattr(e, "review", None)
        d["review"] = _review_json(r) if r else None
        d["can_review"] = (e.status == "completed" and r is None and e.completed_at is not None
                           and e.completed_at >= timezone.now() - timedelta(days=s.REVIEW_WINDOW_DAYS))
    else:
        d["client"] = {"workspace": e.workspace_id, "name": e.workspace.name, "requested_by": s.reviewer_name(e.requested_by),
                       "profile": e.workspace.get_profile_display() if e.workspace.profile else ""}
    return d


@api_view(["GET"])
@handled
def options(request):
    return Response({
        "services": [{"code": c, "label": l} for c, l in SERVICES],
        "client_types": [{"code": c, "label": l} for c, l in CLIENT_TYPES],
        "languages": [{"code": c, "label": l} for c, l in LANGUAGES],
        "states": [{"code": c, "name": n} for c, n in STATE_CHOICES],
        "bodies": [{"code": c, "label": l, "titles": TITLES[c]} for c, l in BODIES],
        "rules": {"min_requests_for_response_time": s.MIN_REQUESTS_FOR_TIME, "min_reviews_for_rating": s.MIN_REVIEWS_FOR_RATING,
                  "request_days": s.REQUEST_DAYS, "inactive_days": s.INACTIVE_DAYS, "review_window_days": s.REVIEW_WINDOW_DAYS},
    })


@api_view(["GET"])
@handled
def advisors(request):
    q = request.query_params
    service = q.get("service") or None
    if service and service not in SERVICE_LABEL:
        raise Refused("Unknown service.", "invalid")
    client_type = q.get("client_type") or None
    if client_type and client_type not in CLIENT_TYPE_LABEL:
        raise Refused("Unknown client type.", "invalid")
    state = q.get("state") or None
    if state and state not in STATES:
        raise Refused("Unknown state.", "invalid")
    language = q.get("language") or None
    if language and language not in LANGUAGE_LABEL:
        raise Refused("Unknown language.", "invalid")
    remote = {"1": True, "0": False}.get(q.get("remote", ""))
    max_fee = q.get("max_fee")
    if max_fee not in (None, ""):
        if not str(max_fee).isdigit():
            raise Refused("max_fee must be a whole number of naira.", "invalid")
        max_fee = int(max_fee)
    else:
        max_fee = None
    text = (q.get("q") or "").strip()[:60] or None
    now = timezone.now()
    s.touch(request.user)
    rows = s.search(service=service, client_type=client_type, state=state, remote=remote, language=language, max_fee=max_fee, q=text, now=now)
    return Response({"count": len(rows), "results": [_card(p, st, why, creds, offered, now) for _, p, st, why, creds, offered in rows[:50]],
                     "ranking_note": "Ranked by fit with what you asked for, then whether they can take you on, then reply speed and "
                                     "reviews from finished bookings. Nobody pays for a higher place."})


@api_view(["GET"])
@handled
def advisor_detail(request, aid):
    p = AdvisorProfile.objects.filter(pk=aid).select_related("firm").prefetch_related("credentials", "reviews").first()
    if p is None or not (s.listed(p) or p.user_id == request.user.pk):
        raise NotFound()
    d = _card(p)
    d["bio"] = p.bio
    reviews = Review.objects.filter(advisor=p, status="published").select_related("author", "engagement").order_by("-created_at")[:50]
    d["reviews"] = [_review_json(r) for r in reviews]
    d["colleagues"] = ([{"id": o.pk, "display_name": o.display_name, "headline": o.headline}
                        for o in p.firm.advisors.exclude(pk=p.pk).filter(published=True) if s.listed(o)] if p.firm else [])
    return Response(d)


@api_view(["GET"])
@handled
def firm_detail(request, fid):
    f = Firm.objects.filter(pk=fid).first()
    if f is None:
        raise NotFound()
    people = [p for p in f.advisors.filter(published=True).prefetch_related("credentials", "reviews") if s.listed(p)]
    if not people:
        raise NotFound()
    return Response({**_firm_json(f), "advisors": [_card(p) for p in people]})


# ── the accountant's own area ──
def _own(request):
    p = getattr(request.user, "advisor_profile", None)
    if p is None:
        raise Refused("Set up your accountant profile first.", "not_started")
    return p


def _me_json(p):
    d = _card(p)
    open_n = s.open_clients(p)
    d.update({"bio": p.bio, "published": p.published, "publish_consent_at": p.publish_consent_at, "listed": s.listed(p),
              "capacity": p.capacity, "open_clients": open_n, "away": p.away, "away_until": p.away_until, "show_activity": p.show_activity,
              "services_chosen": p.services, "client_types_chosen": p.client_types, "languages_chosen": p.languages,
              "all_credentials": [_cred_json(c, public=False) for c in p.credentials.order_by("-created_at")],
              "firm_id": p.firm_id,
              "held_back": [{"code": c, "label": SERVICE_LABEL[c],
                             "reason": "Shown once your firm's FRC register listing is checked." if c == "audit"
                             else "Shown once a CITN membership or tax agent accreditation is checked."}
                            for c in p.services if c in SERVICE_LABEL and not s.can_offer(p, c)]})
    return d


EDITABLE = {"display_name": 80, "headline": 120, "bio": 1200}


def _apply(p, data):
    for k, n in EDITABLE.items():
        if k in data:
            v = str(data[k] or "").strip()
            if k == "display_name" and not v:
                raise Refused("Enter the name clients will see.", "invalid")
            setattr(p, k, v[:n])
    if "state" in data:
        if data["state"] and data["state"] not in STATES:
            raise Refused("Unknown state.", "invalid")
        p.state = data["state"] or ""
    for k in ("remote", "away", "show_activity"):
        if k in data:
            if not isinstance(data[k], bool):
                raise Refused("%s must be true or false." % k, "invalid")
            setattr(p, k, data[k])
    if "away_until" in data:
        p.away_until = _parse_end(data["away_until"])
    if "services" in data:
        p.services = _codes(data["services"], SERVICE_LABEL, "Services")
    if "client_types" in data:
        p.client_types = _codes(data["client_types"], CLIENT_TYPE_LABEL, "Client types")
    if "languages" in data:
        p.languages = _codes(data["languages"], LANGUAGE_LABEL, "Languages")
    for k in ("years_experience", "capacity", "fee_from_ngn", "fee_to_ngn"):
        if k in data:
            v = data[k]
            if v in (None, "") and k.startswith("fee"):
                setattr(p, k, None)
                continue
            if isinstance(v, bool) or not str(v).isdigit():
                raise Refused("%s must be a whole number." % k, "invalid")
            setattr(p, k, int(v))
    if not 1 <= p.capacity <= 200:
        raise Refused("Capacity is how many clients you take at once: from 1 to 200.", "invalid")
    if p.years_experience > 60:
        raise Refused("Years of experience looks too high.", "invalid")
    if p.fee_from_ngn is not None and p.fee_to_ngn is not None and p.fee_to_ngn < p.fee_from_ngn:
        raise Refused("The top of the fee range is below the bottom.", "invalid")
    if "firm" in data:
        f = data["firm"]
        if f in (None, ""):
            p.firm = None
        elif isinstance(f, dict):
            name = str(f.get("name") or "").strip()
            if not name:
                raise Refused("Name the firm.", "invalid")
            p.firm = Firm.objects.create(name=name[:120], state=f.get("state") if f.get("state") in STATES else "", city=str(f.get("city") or "")[:80],
                                         created_by=p.user)
        else:
            firm = Firm.objects.filter(pk=f).first()
            if firm is None:
                raise Refused("That firm is not on Cee Ledger.", "invalid")
            p.firm = firm


@api_view(["GET", "POST", "PATCH"])
@handled
def me(request):
    s.touch(request.user)
    p = getattr(request.user, "advisor_profile", None)
    if request.method == "GET":
        return Response({"profile": _me_json(p) if p else None})
    if request.method == "POST":
        if p is not None:
            raise Refused("You already have a profile.", "invalid")
        p = AdvisorProfile(user=request.user, display_name="")
        _apply(p, request.data)
        if not p.display_name:
            raise Refused("Enter the name clients will see.", "invalid")
        p.save()
        return Response({"profile": _me_json(p)}, status=201)
    if p is None:
        raise Refused("Set up your accountant profile first.", "not_started")
    _apply(p, request.data)
    p.save()
    return Response({"profile": _me_json(p)})


@api_view(["POST"])
@handled
def me_publish(request, action):
    p = _own(request)
    if action == "publish":
        s.publish(p, request.data.get("consent"))
    elif action == "unpublish":
        s.unpublish(p)
    else:
        raise NotFound()
    return Response({"profile": _me_json(p)})


@api_view(["POST"])
@handled
def me_credentials(request):
    p = _own(request)
    year = request.data.get("year_admitted")
    if year not in (None, ""):
        if not str(year).isdigit() or not 1960 <= int(year) <= timezone.now().year:
            raise Refused("Enter the year you were admitted.", "invalid")
        year = int(year)
    else:
        year = None
    s.add_credential(p, request.data.get("body"), request.data.get("member_number"), request.data.get("title", ""), year,
                     request.data.get("other_body_name", "") or "")
    return Response({"profile": _me_json(p)}, status=201)


@api_view(["DELETE"])
@handled
def me_credential(request, cid):
    p = _own(request)
    deleted, _ = Credential.objects.filter(profile=p, pk=cid).delete()
    if not deleted:
        raise NotFound()
    return Response({"profile": _me_json(p)})


@api_view(["GET"])
@handled
def me_requests(request):
    p = _own(request)
    s.touch(request.user)
    s.expire_old()
    rows = p.engagements.select_related("workspace", "requested_by").order_by("-created_at")[:100]
    return Response([_engagement_json(e, "advisor") for e in rows])


@api_view(["POST"])
@handled
def me_request_action(request, eid, action):
    if action == "accept":
        e = s.accept(request.user, eid)
    elif action == "decline":
        e = s.decline(request.user, eid, request.data.get("reason", ""))
    elif action == "finish":
        e = s.advisor_complete(request.user, eid)
    else:
        raise NotFound()
    return Response(_engagement_json(e, "advisor"))


@api_view(["POST"])
@handled
def me_review_reply(request, rid):
    r = s.reply_to_review(request.user, rid, request.data.get("reply"))
    return Response(_review_json(r))


@api_view(["POST"])
@handled
def review_report(request, rid):
    s.report_review(request.user, rid, request.data.get("reason"))
    return Response({"ok": True}, status=201)


# ── the client's side ──
@api_view(["GET", "POST"])
@handled
def ws_requests(request, pk):
    ws, _ = owner_member(request, pk, "ask an accountant for help")
    if request.method == "POST":
        security.require_fresh(request)  # it can give someone access to the books
        aid = request.data.get("advisor")
        if isinstance(aid, bool) or not str(aid).isdigit():
            raise Refused("Choose an accountant.", "invalid")
        e = s.request_engagement(ws, request.user, int(aid), request.data.get("service"), request.data.get("message", ""),
                                 request.data.get("share_consent"), _parse_end(request.data.get("access_ends")))
        return Response(_engagement_json(e, "client"), status=201)
    s.expire_old()
    rows = Engagement.objects.filter(workspace=ws).select_related("advisor", "advisor__firm").order_by("-created_at")[:100]
    return Response([_engagement_json(e, "client") for e in rows])


@api_view(["POST"])
@handled
def ws_request_action(request, pk, eid, action):
    ws, _ = owner_member(request, pk, "manage requests to accountants")
    if action == "withdraw":
        e = s.withdraw(ws, request.user, eid)
    elif action == "finish":
        e = s.complete(ws, request.user, eid, end_access=request.data.get("end_access", True) is not False)
    elif action == "review":
        d = request.data
        s.write_review(ws, request.user, eid, d.get("rating"), d.get("comment", ""), d.get("communication"), d.get("expertise"), d.get("value"))
        e = Engagement.objects.get(pk=eid)
    else:
        raise NotFound()
    return Response(_engagement_json(e, "client"))


# ── Cee Ledger staff ──
def _staff(request):
    if not request.user.is_staff:
        raise NotFound()


@api_view(["GET"])
@handled
def staff_checks(request):
    _staff(request)
    pending = Credential.objects.filter(status="pending").select_related("profile").order_by("created_at")[:200]
    firms = [f for f in Firm.objects.filter(frc_checked_at__isnull=True).prefetch_related("advisors")[:500]
             if any("audit" in (a.services or []) for a in f.advisors.all())][:200]
    reports = ReviewReport.objects.filter(resolved_at__isnull=True).select_related("review")[:200]
    return Response({
        "credentials": [{**_cred_json(c, public=False), "advisor": c.profile.display_name, "advisor_id": c.profile_id} for c in pending],
        "firms": [{"id": f.pk, "name": f.name} for f in firms],
        "reports": [{"id": r.pk, "review": r.review_id, "reason": r.reason, "comment": r.review.comment, "created_at": r.created_at} for r in reports],
    })


@api_view(["POST"])
@handled
def staff_credential(request, cid):
    _staff(request)
    c = Credential.objects.filter(pk=cid).first()
    if c is None:
        raise NotFound()
    verified = request.data.get("verified")
    if not isinstance(verified, bool):
        raise Refused("verified must be true or false.", "invalid")
    s.check_credential(request.user, c, verified, request.data.get("note"))
    return Response(_cred_json(c, public=False))


@api_view(["POST"])
@handled
def staff_firm_frc(request, fid):
    _staff(request)
    f = Firm.objects.filter(pk=fid).first()
    if f is None:
        raise NotFound()
    number = str(request.data.get("register_number") or "").strip()
    if not number:
        raise Refused("Enter the firm's FRC register number as the register shows it.", "invalid")
    f.frc_register_number, f.frc_checked_at, f.frc_checked_by = number[:60], timezone.now(), request.user
    f.save()
    return Response(_firm_json(f))


@api_view(["POST"])
@handled
def staff_review_hide(request, rid):
    _staff(request)
    if not Review.objects.filter(pk=rid).exists():
        raise NotFound()
    s.hide_review(request.user, rid, request.data.get("reason"))
    return Response({"ok": True})
