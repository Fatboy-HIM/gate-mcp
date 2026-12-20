"""Staff tools for the company's own data protection duties. The Django admin is not served in production, so
these are the way staff keep the breach record, answer requests about personal data, erase a person and see
which books have passed their retention date. Every endpoint needs a staff account with two-factor sign-in
(security.require_staff); anything that changes a record also needs a fresh password check.

  /api/staff/breaches/                    Nigeria Data Protection Act 2023, s.40(2), (3) and (8)
  /api/staff/data-requests/               s.34 to s.38 (rights), replies and closing
  /api/staff/data-requests/<id>/erase/    s.34(1)(d) with the tax duty in NTAA 2025 s.31(5); see ledger/retention.py
  /api/staff/retention/                   s.24(1)(d) (keep no longer than needed)
  /api/staff/workspaces/<id>/legal-hold/  stop destruction while an audit or dispute is open
"""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from . import audit, retention, security, services
from .models import BreachRecord, DataRequest, Workspace
from .views import _truth, _whole, handled

TEXT_LIMITS = {"title": 160, "what_happened": 5000, "data_categories": 300, "risk_reason": 500, "measures": 5000,
               "ndpc_reference": 80, "late_reason": 500}
TIME_FIELDS = ("aware_at", "occurred_from", "occurred_to", "ndpc_notified_at", "people_notified_at", "closed_at")


def _body(request):
    if not isinstance(request.data, dict):
        raise services.Refused("Send a JSON object.", "invalid")
    return request.data


def _when(raw, name):
    if raw in (None, ""):
        return None
    dt = parse_datetime(str(raw)) if isinstance(raw, str) else None
    if dt is None:
        raise services.Refused("%s must be a date and time, for example 2026-12-19T14:30:00+01:00." % name, "invalid")
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt)  # read in Lagos time, like every other date in the app
    if dt > timezone.now() + timedelta(minutes=5):
        raise services.Refused("%s cannot be in the future." % name, "invalid")
    return dt


def _breach_json(b, now=None):
    now = now or timezone.now()
    return services.to_json({
        "id": b.pk, "title": b.title, "aware_at": b.aware_at, "occurred_from": b.occurred_from, "occurred_to": b.occurred_to,
        "what_happened": b.what_happened, "data_categories": b.data_categories, "people_affected": b.people_affected,
        "risk": b.risk, "risk_label": b.get_risk_display(), "risk_reason": b.risk_reason, "measures": b.measures,
        "ndpc_due_at": b.ndpc_due_at, "ndpc_notified_at": b.ndpc_notified_at, "ndpc_reference": b.ndpc_reference,
        "late_reason": b.late_reason, "people_notified_at": b.people_notified_at, "closed_at": b.closed_at,
        "owed": {"tell_ndpc": b.needs_ndpc(), "tell_people": b.needs_people(), "ndpc_overdue": b.ndpc_overdue(now)},
        "recorded_by": b.recorded_by.get_username() if b.recorded_by_id else None, "created_at": b.created_at,
    })


def _apply_breach(b, d):
    for f, limit in TEXT_LIMITS.items():
        if f in d:
            setattr(b, f, str(d[f] or "").strip()[:limit])
    for f in TIME_FIELDS:
        if f in d:
            setattr(b, f, _when(d[f], f))
    if "risk" in d:
        if d["risk"] not in BreachRecord.Risk.values:
            raise services.Refused("risk must be one of: %s." % ", ".join(BreachRecord.Risk.values), "invalid")
        b.risk = d["risk"]
    if "people_affected" in d:
        b.people_affected = None if d["people_affected"] in (None, "") else _whole(d["people_affected"], "people_affected")
        if b.people_affected is not None and b.people_affected < 0:
            raise services.Refused("people_affected cannot be negative.", "invalid")
    if not b.title or not b.what_happened or b.aware_at is None or not b.risk:
        raise services.Refused("A breach needs a title, what happened, when you became aware of it, and the risk.", "invalid")
    if b.risk == BreachRecord.Risk.UNLIKELY and not b.risk_reason:
        raise services.Refused("Say why the breach is unlikely to put anyone at risk. That reason is the record of not reporting it.", "invalid")
    if b.ndpc_notified_at and b.ndpc_notified_at < b.aware_at:
        raise services.Refused("The Commission cannot have been told before you became aware of the breach.", "invalid")
    if b.notified_late() and not b.late_reason:
        raise services.Refused("The Commission was told after 72 hours. Record the reason for the delay in late_reason.", "invalid")
    if b.closed_at and b.needs_ndpc():
        raise services.Refused("Tell the Commission and record when before closing this breach.", "blocked")
    if b.closed_at and b.needs_people():
        raise services.Refused("Tell the people affected and record when before closing this high-risk breach.", "blocked")


@api_view(["GET", "POST"])
@handled
def breaches(request):
    security.require_staff(request, "see the breach record")
    if request.method == "GET":
        now = timezone.now()
        return Response([_breach_json(b, now) for b in BreachRecord.objects.select_related("recorded_by")[:200]])
    security.require_fresh(request)
    b = BreachRecord(recorded_by=request.user)
    _apply_breach(b, _body(request))
    try:
        b.save()
    except IntegrityError:
        raise services.Refused("The breach record does not add up. Check the dates and what is still owed.", "invalid")
    return Response(_breach_json(b), status=201)


@api_view(["GET", "PATCH"])
@handled
def breach_detail(request, bid):
    security.require_staff(request, "see the breach record")
    b = BreachRecord.objects.filter(pk=bid).first()
    if b is None:
        raise NotFound()
    if request.method == "PATCH":
        security.require_fresh(request)
        _apply_breach(b, _body(request))
        try:
            with transaction.atomic():
                b.save()
        except IntegrityError:
            raise services.Refused("The breach record does not add up. Check the dates and what is still owed.", "invalid")
    return Response(_breach_json(b))


def _staff_request_json(r):
    return services.to_json({"id": r.pk, "username": r.username, "kind": r.kind, "kind_label": r.get_kind_display(), "detail": r.detail,
                             "status": r.status, "response": r.response, "created_at": r.created_at, "due_on": r.due_on,
                             "overdue": r.overdue, "closed_at": r.closed_at})


@api_view(["GET"])
@handled
def data_requests(request):
    security.require_staff(request, "see requests about personal data")
    qs = DataRequest.objects.all()
    if request.GET.get("status") in DataRequest.Status.values:
        qs = qs.filter(status=request.GET["status"])
    return Response([_staff_request_json(r) for r in qs.order_by("due_on", "id")[:500]])


@api_view(["POST"])
@handled
def data_request_reply(request, rid):
    security.require_staff(request, "answer requests about personal data")
    security.require_fresh(request)
    r = DataRequest.objects.filter(pk=rid).first()
    if r is None:
        raise NotFound()
    d = _body(request)
    status = d.get("status")
    if status not in (DataRequest.Status.DONE, DataRequest.Status.DECLINED):
        raise services.Refused("status must be done or declined.", "invalid")
    response = str(d.get("response", "")).strip()[:1000]
    if not response:
        raise services.Refused("Write the reply the person will read. A declined request must say why.", "invalid")
    if r.status != DataRequest.Status.OPEN:
        raise services.Refused("This request is already closed.", "already_on")
    if r.kind == DataRequest.Kind.ERASURE and status == DataRequest.Status.DONE:
        raise services.Refused("Use the erase action to complete an erasure request, so the data is actually erased.", "invalid")
    r.status, r.response, r.closed_at = status, response, timezone.now()
    r.save()
    return Response(_staff_request_json(r))


@api_view(["GET", "POST"])
@handled
def data_request_erase(request, rid):
    security.require_staff(request, "erase a person's data")
    r = DataRequest.objects.select_related("user").filter(pk=rid, kind=DataRequest.Kind.ERASURE).first()
    if r is None:
        raise NotFound()
    if r.user is None or (not r.user.is_active and r.user.username == retention.erased_name(r.user)):
        raise services.Refused("This person's details are already erased.", "already_on")
    if r.status != DataRequest.Status.OPEN:
        raise services.Refused("This request is already closed.", "already_on")
    if r.user_id == request.user.pk:
        raise services.Refused("Ask another member of staff to erase your own account.", "same_person")
    if request.method == "GET":
        return Response(retention.erasure_plan(r.user))
    security.require_fresh(request)
    if _truth(_body(request).get("confirm"), "confirm") is not True:
        raise services.Refused("Send confirm: true to erase. Get the plan first with GET.", "invalid")
    plan = retention.erase_person(r.user, r)
    r.refresh_from_db()
    return Response({"done": plan, "request": _staff_request_json(r)})


@api_view(["GET"])
@handled
def retention_report(request):
    security.require_staff(request, "see the retention report")
    if request.GET.get("all") == "1":
        return Response([retention.retention_status(ws) for ws in Workspace.objects.order_by("pk")[:2000]])
    return Response(retention.due_for_destruction())


@api_view(["POST"])
@handled
def legal_hold(request, pk):
    security.require_staff(request, "place a legal hold")
    security.require_fresh(request)
    ws = Workspace.objects.filter(pk=pk).first()
    if ws is None:
        raise NotFound()
    d = _body(request)
    hold = _truth(d.get("hold"), "hold")
    reason = str(d.get("reason", "")).strip()[:200]
    if hold and not reason:
        raise services.Refused("Say why the books must be kept, for example the tax audit or case it is for.", "invalid")
    ws.legal_hold, ws.legal_hold_reason = hold, (reason if hold else "")
    ws.save(update_fields=["legal_hold", "legal_hold_reason"])
    audit.append(ws, request.user, "Placed a legal hold on the books" if hold else "Lifted the legal hold on the books",
                 {"reason": reason} if hold else {})
    return Response(retention.retention_status(ws))
