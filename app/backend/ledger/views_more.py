"""The accountant's own area, plus the tools on the Settings page: team, accounts, export, data requests, rate coverage.

The accountant area is a separate set of endpoints. An owner who calls them gets 403 with a plain message,
and nothing the accountant writes there (working notes) is ever copied into the workspace audit log the owner can read.
"""
import csv
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from .reference import PLATFORMS, platform as platform_info
from .yearend import missing_weekdays
from . import audit, security, services
from .models import Account, AccountantNote, DataRequest, Membership, NafemRate
from .views import dec_field, handled, member

ACCOUNTANT_ONLY = "This area is for the accountant only."


def accountant_member(request, pk):
    return member(request, pk, roles=["accountant"], denied=ACCOUNTANT_ONLY)


def owner_member(request, pk, what="do this"):
    return member(request, pk, roles=["owner"], denied="Only the account owner can %s." % what)


# ── the accountant's area ──
@api_view(["GET"])
@handled
def accountant_overview(request, pk):
    ws, _ = accountant_member(request, pk)
    so = services._signoff(ws)
    items = services.review_items(ws)
    accounts = []
    for row in services.balance_proofs(ws):
        if row.get("state") == "no_statement":
            accounts.append({"account": row["account"], "name": row["name"], "state": "no_statement"})
            continue
        diff = row["proof"].difference
        accounts.append({"account": row["account"], "name": row["name"], "as_of": row["as_of"],
                         "state": "agrees" if diff == 0 else "difference", "difference": diff,
                         "reason": row["reason"].reason if row["reason"] else None,
                         "attested": row["attested"], "attested_by": row["attested_by"]})
    asks = [e for e in ws.audit.order_by("-seq")[:300] if e.action.startswith("Asked the accountant to reopen")][:5]
    return Response(services.to_json({
        "workspace": {"id": ws.pk, "name": ws.name, "taxpayer_type": ws.taxpayer_type, "method": ws.method, "deduct_fees": ws.deduct_fees,
                      "carry_back_days": ws.carry_back_days, "first_dollar_year": ws.first_dollar_year},
        "signoff": {"prepared_by": so.prepared_by.get_username() if so.prepared_by_id else None, "prepared_at": so.prepared_at,
                    "approved_by": so.approved_by.get_username() if so.approved_by_id else None, "approved_at": so.approved_at, "locked": so.locked},
        "rules": {"reviewed": ws.rules_reviewed_by_id is not None,
                  "by": ws.rules_reviewed_by.get_username() if ws.rules_reviewed_by_id else None, "at": ws.rules_reviewed_at,
                  "rulepack": services.RULEPACK},
        "open_items": {"block": sum(1 for i in items if i["severity"] == "BLOCK"), "total": len(items)},
        "accounts": accounts,
        "reopen_requests": [{"at": e.ts, "by": e.actor, "text": e.action.split("Reason: ", 1)[-1]} for e in asks],
        "notes": [{"id": n.pk, "author": n.author.get_username(), "body": n.body, "at": n.created_at}
                  for n in ws.accountant_notes.select_related("author")[:100]],
    }))


@api_view(["GET", "POST"])
@handled
def accountant_notes(request, pk):
    ws, _ = accountant_member(request, pk)
    if request.method == "POST":
        body = str(request.data.get("body", "")).strip()
        if not body:
            raise services.Refused("Write something first.", "invalid")
        if len(body) > 2000:
            raise services.Refused("Keep a note under 2,000 characters.", "invalid")
        n = AccountantNote.objects.create(workspace=ws, author=request.user, body=body)
        return Response({"id": n.pk, "author": n.author.get_username(), "body": n.body, "at": n.created_at}, status=201)
    return Response([{"id": n.pk, "author": n.author.get_username(), "body": n.body, "at": n.created_at}
                     for n in ws.accountant_notes.select_related("author")[:100]])


# ── team ──
def _member_json(m):
    return {"id": m.pk, "username": m.user.get_username(), "email": security.mask_email(m.user.email), "role": m.role,
            "access_ends": m.access_ends, "revoked": m.revoked}


def _parse_end(raw):
    if raw in (None, ""):
        return None
    try:
        d = date.fromisoformat(str(raw))
    except ValueError:
        raise services.Refused("Use a date such as 2027-03-31.", "invalid") from None
    if d < timezone.localdate():
        raise services.Refused("The end date cannot be in the past.", "invalid")
    return d


@api_view(["GET"])
@handled
def team(request, pk):
    ws, _ = owner_member(request, pk, "manage who has access")
    return Response([_member_json(m) for m in ws.memberships.select_related("user").order_by("role", "id")])


def _invitation_json(i):
    return {"id": i.pk, "email": i.email, "masked_email": security.mask_email(i.email), "access_ends": i.access_ends, "created_at": i.created_at,
            "expires_at": i.expires_at, "status": i.status}


@api_view(["GET", "POST"])
@handled
def invitations(request, pk):
    ws, _ = owner_member(request, pk, "invite an accountant")
    if request.method == "POST":
        security.require_fresh(request)
        inv = services.invite_accountant(ws, request.user, request.data.get("email"), _parse_end(request.data.get("access_ends")))
        return Response(_invitation_json(inv), status=201)
    waiting = ws.invitations.filter(status="pending", expires_at__gt=timezone.now()).order_by("-created_at")
    return Response([_invitation_json(i) for i in waiting])


@api_view(["POST"])
@handled
def invitation_cancel(request, pk, iid):
    ws, _ = owner_member(request, pk, "cancel an invitation")
    services.cancel_invitation(ws, request.user, iid)
    return Response({"ok": True})


@api_view(["POST"])
@handled
def invitation_answer(request, iid, answer):
    """The person the invitation was sent to accepts or declines it."""
    if answer not in ("accept", "decline"):
        raise NotFound()
    if answer == "accept":
        ws = services.accept_invitation(request.user, iid)
        return Response({"workspace": ws.pk, "name": ws.name})
    services.decline_invitation(request.user, iid)
    return Response({"ok": True})


@api_view(["PATCH"])
@handled
def team_member(request, pk, mid):
    ws, _ = owner_member(request, pk, "manage who has access")
    security.require_fresh(request)
    m = ws.memberships.select_related("user").filter(pk=mid).first()
    if m is None:
        raise NotFound()
    if m.user_id == request.user.pk or m.role == "owner":
        raise services.Refused("The owner's own access cannot be changed here.", "invalid")
    d = request.data
    if "access_ends" in d:
        m.access_ends = _parse_end(d["access_ends"])
    if "revoked" in d:
        m.revoked = d["revoked"] if isinstance(d["revoked"], bool) else _bad("revoked")
    m.save()
    audit.append(ws, request.user, "%s access for %s" % ("Removed" if m.revoked else "Updated", m.user.get_username()),
                 {"access_ends": m.access_ends, "revoked": m.revoked})
    return Response(_member_json(m))


# ── accounts ──
def _account_json(a):
    return {"id": a.pk, "name": a.name, "kind": a.kind, "opening_balance": a.opening_balance, "opening_as_of": a.opening_as_of,
            "archived": a.archived, "rows": a.transactions.count(), "platform": a.platform,
            "platform_status": platform_info(a.platform) if a.platform else None}


@api_view(["GET", "POST"])
@handled
def accounts(request, pk):
    if request.method == "POST":
        ws, _ = owner_member(request, pk, "add accounts")
        services.ensure_unlocked(ws)
        name = str(request.data.get("name", "")).strip()
        kind = request.data.get("kind")
        if not name or len(name) > 80:
            raise services.Refused("Give the account a name of up to 80 characters.", "invalid")
        if kind not in Account.Kind.values:
            raise services.Refused("Choose bank, exchange or wallet.", "invalid")
        opening = dec_field(request.data, "opening_balance", required=False) or Decimal("0")
        as_of = _parse_any_date(request.data.get("opening_as_of"))
        if kind == "bank" and opening != 0 and as_of is None:
            raise services.Refused("Say what date the opening balance is for.", "invalid")
        plat = _platform(request.data.get("platform"), kind)
        try:
            with transaction.atomic():  # a savepoint, so a duplicate name cannot poison an outer transaction
                a = Account.objects.create(workspace=ws, name=name, kind=kind, opening_balance=opening, opening_as_of=as_of, platform=plat)
        except IntegrityError:
            raise services.Refused("You already have an account called %s." % name, "invalid") from None
        audit.append(ws, request.user, "Added the account %s" % name, {"kind": kind})
        return Response(services.to_json(_account_json(a)), status=201)
    ws, _ = member(request, pk)
    return Response(services.to_json([_account_json(a) for a in ws.accounts.order_by("archived", "kind", "name")]))


def _platform(raw, kind):
    key = str(raw or "")
    if not key:
        return ""
    if key not in PLATFORMS:
        raise services.Refused("Choose a platform from the list, or leave it empty.", "invalid")
    if kind == "bank":
        raise services.Refused("A bank account has no exchange platform.", "invalid")
    return key


def _parse_any_date(raw):
    if raw in (None, ""):
        return None
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        raise services.Refused("Use a date such as 2026-10-29.", "invalid") from None


@api_view(["PATCH"])
@handled
def account_detail(request, pk, aid):
    ws, _ = owner_member(request, pk, "change accounts")
    services.ensure_unlocked(ws)
    a = ws.accounts.filter(pk=aid).first()
    if a is None:
        raise NotFound()
    d, changes = request.data, {}
    if "name" in d:
        name = str(d["name"]).strip()
        if not name or len(name) > 80:
            raise services.Refused("Give the account a name of up to 80 characters.", "invalid")
        changes["name"] = name
    if "opening_balance" in d:
        changes["opening_balance"] = dec_field(d, "opening_balance")
    if "opening_as_of" in d:
        changes["opening_as_of"] = _parse_any_date(d["opening_as_of"])
    if "archived" in d:
        changes["archived"] = d["archived"] if isinstance(d["archived"], bool) else _bad("archived")
    if "platform" in d:
        changes["platform"] = _platform(d["platform"], a.kind)
    for k, v in changes.items():
        setattr(a, k, v)
    try:
        with transaction.atomic():
            a.save()
    except IntegrityError:
        raise services.Refused("You already have an account with that name.", "invalid") from None
    audit.append(ws, request.user, "Changed the account %s" % a.name, {k: v for k, v in changes.items()})
    return Response(services.to_json(_account_json(a)))


def _bad(name):
    raise services.Refused("%s must be true or false." % name, "invalid")


# ── export ──
def _cell(v):
    """Spreadsheet programs run text that starts with = + - or @ as a formula. Defuse it."""
    s = "" if v is None else str(v)
    return "'" + s if s.lstrip(" \t\r\n")[:1] in ("=", "+", "-", "@") and not _is_number(s) else s


def _is_number(s):
    try:
        Decimal(s)
        return True
    except Exception:
        return False


@api_view(["GET"])
@handled
def export(request, pk):
    ws, _ = owner_member(request, pk, "export the workspace")
    security.require_fresh(request)
    audit.append(ws, request.user, "Exported the workspace data", {"type": request.GET.get("type", "json")})
    cols = ["id", "occurred_on", "account", "kind", "description", "reference", "asset", "units", "fiat_amount", "usd_amount", "fee_usd",
            "counter_asset", "counter_units", "category", "label", "source", "source_ref", "own_rate", "off_platform", "no_market_value"]
    rows = list(ws.transactions.select_related("account"))
    if request.GET.get("type") == "csv":  # not ?format=, which Django REST framework reserves
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="cee-ledger-transactions.csv"'
        w = csv.writer(resp)
        w.writerow(cols)
        for t in rows:
            w.writerow([_cell(t.account.name if c == "account" else getattr(t, c)) for c in cols])
        return resp
    data = services.to_json({
        "workspace": {"name": ws.name, "tax_id": ws.tax_id, "taxpayer_type": ws.taxpayer_type, "method": ws.method, "deduct_fees": ws.deduct_fees,
                      "carry_back_days": ws.carry_back_days, "first_dollar_year": ws.first_dollar_year, "other_income_ngn": ws.other_income_ngn},
        "accounts": [_account_json(a) for a in ws.accounts.all()],
        "transactions": [{c: (t.account.name if c == "account" else getattr(t, c)) for c in cols} for t in rows],
        "matches": [{"sale": m.sale_id, "credit": m.credit_id, "difference": m.difference, "by": m.by.get_username(), "at": m.at}
                    for m in ws.matches.select_related("by")],
        "audit": [{"seq": e.seq, "at": e.ts, "actor": e.actor, "action": e.action, "hash": e.entry_hash} for e in ws.audit.order_by("seq")],
    })
    resp = JsonResponse(data, json_dumps_params={"indent": 2})
    resp["Content-Disposition"] = 'attachment; filename="cee-ledger-export.json"'
    return resp


# ── a person's data requests (access, correction, erasure and so on) ──
def _request_json(r):
    return {"id": r.pk, "kind": r.kind, "kind_label": r.get_kind_display(), "detail": r.detail, "status": r.status,
            "response": r.response, "created_at": r.created_at, "due_on": r.due_on, "closed_at": r.closed_at}


@api_view(["GET", "POST"])
@handled
def data_requests(request):
    if request.method == "POST":
        kind = request.data.get("kind")
        if kind not in DataRequest.Kind.values:
            raise services.Refused("Choose what you want us to do.", "invalid")
        detail = str(request.data.get("detail", "")).strip()[:1000]
        if DataRequest.objects.filter(user=request.user, status="open").count() >= 10:
            raise services.Refused("You already have several open requests. Wait for a reply first.", "too_many")
        r = DataRequest.objects.create(user=request.user, username=request.user.get_username(), kind=kind, detail=detail)
        return Response(_request_json(r), status=201)
    return Response([_request_json(r) for r in DataRequest.objects.filter(user=request.user)[:50]])


# ── rate coverage ──
@api_view(["GET"])
def rates_summary(request):
    qs = NafemRate.objects.order_by("on")
    first, last = qs.first(), qs.last()
    days = list(qs.values_list("on", flat=True))
    return Response(services.to_json({"count": qs.count(), "first": first.on if first else None, "last": last.on if last else None,
                     "substitutes": qs.filter(is_substitute=True).count(), "missing_weekdays": missing_weekdays(days)[-60:]}))


def health(request):
    """For a load balancer: 200 if the process is up and the database answers."""
    try:
        connection.ensure_connection()
        with connection.cursor() as c:
            c.execute("SELECT 1")
    except Exception:
        return JsonResponse({"ok": False}, status=503)
    return JsonResponse({"ok": True})
