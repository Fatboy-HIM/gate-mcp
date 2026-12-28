"""HTTP API. Each view checks membership first (a stranger gets 404, not 403, so workspace ids do not leak),
then role, then calls into services."""
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib.auth import logout
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from rest_framework import serializers
from rest_framework.decorators import api_view, parser_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from . import audit, reference, security, services, statements, yearend
from .models import Account, Membership, NafemRate, RateChange, Transaction, Workspace

STATUS = {"role": 403, "reauth": 403, "locked": 409, "stale": 409, "same_person": 409, "blocked": 409, "already_linked": 409, "not_prepared": 409,
          "rules": 409, "difference": 409, "not_approved": 409, "already_on": 409, "not_started": 409, "not_on": 409, "required": 409,
          "too_soon": 429, "too_many_tries": 429, "too_many": 429, "throttled": 429, "sms_unavailable": 503}


def handled(fn):
    @wraps(fn)
    def inner(request, *a, **kw):
        try:
            return fn(request, *a, **kw)
        except services.Refused as e:
            return Response({"error": str(e), "code": e.code}, status=STATUS.get(e.code, 400))
    return inner


def member(request, pk, roles=None, denied="Your role cannot do this."):
    m = (Membership.objects.select_related("workspace").filter(workspace_id=pk, user=request.user, revoked=False).first())
    if m is None or (m.access_ends and m.access_ends < timezone.localdate()):
        raise NotFound()
    if roles and m.role not in roles:
        raise PermissionDenied(denied)
    return m.workspace, m.role


def _truth(v, name):
    if not isinstance(v, bool):
        raise services.Refused("%s must be true or false." % name, "invalid")
    return v


def _whole(v, name):
    if isinstance(v, bool) or not isinstance(v, (int, str)) or not str(v).strip().lstrip("-").isdigit():
        raise services.Refused("%s must be a whole number." % name, "invalid")
    return int(v)


def dec_field(data, key, required=True):
    raw = data.get(key)
    if raw in (None, ""):
        if required:
            raise services.Refused("%s is required." % key, "invalid")
        return None
    if isinstance(raw, float) or isinstance(raw, bool):
        raise services.Refused("%s must be sent as a string, for example \"1250.50\"." % key, "invalid")
    try:
        v = Decimal(str(raw))
    except InvalidOperation:
        raise services.Refused("%s is not a number." % key, "invalid")
    if not v.is_finite():
        raise services.Refused("%s must be finite." % key, "invalid")
    return v


# ── auth (plain Django views: login must be CSRF protected and rate limited, and has no session yet) ──
@require_GET
@ensure_csrf_cookie
def csrf(request):
    return JsonResponse({"csrfToken": get_token(request)})


@require_POST
@csrf_protect
def logout_view(request):
    logout(request)
    return JsonResponse({"ok": True})


@api_view(["GET"])
def me(request):
    ms = Membership.objects.filter(user=request.user, revoked=False).exclude(access_ends__lt=timezone.localdate()).select_related("workspace")
    return Response({"username": request.user.get_username(), "setup_needed": security.missing(request.user),
                     "workspaces": [{"id": m.workspace_id, "name": m.workspace.name, "role": m.role, "profile": m.workspace.profile} for m in ms],
                     "invitations": [{"id": i.pk, "workspace": i.workspace.name, "from": i.invited_by.get_username(), "access_ends": i.access_ends, "expires_at": i.expires_at}
                                     for i in services.pending_invitations(request.user)]})


# ── workspaces ──
@api_view(["GET", "POST"])
@handled
def workspaces(request):
    if request.method == "POST":
        name = str(request.data.get("name", "")).strip()
        if not name:
            raise services.Refused("Give the workspace a name.", "invalid")
        prof = str(request.data.get("profile") or "")
        if prof and prof not in Workspace.Profile.values:
            raise services.Refused("Choose who these books are for.", "invalid")
        ws = Workspace.objects.create(name=name[:120], tax_id=str(request.data.get("tax_id", ""))[:40], profile=prof)
        Membership.objects.create(workspace=ws, user=request.user, role="owner")
        audit.append(ws, request.user, "Created the workspace", {"name": ws.name})
        return Response({"id": ws.pk, "name": ws.name, "profile": ws.profile}, status=201)
    ms = Membership.objects.filter(user=request.user, revoked=False).exclude(access_ends__lt=timezone.localdate()).select_related("workspace")
    return Response([{"id": m.workspace_id, "name": m.workspace.name, "role": m.role, "profile": m.workspace.profile} for m in ms])


@api_view(["GET", "PATCH"])
@handled
def workspace_detail(request, pk):
    ws, role = member(request, pk)
    if request.method == "PATCH":
        if role != "owner":
            raise PermissionDenied("Only the owner can change settings.")
        services.ensure_unlocked(ws)
        d = request.data
        changes = {}
        if "name" in d:
            name = str(d["name"]).strip()
            if not name:
                raise services.Refused("Give the workspace a name.", "invalid")
            changes["name"] = name[:120]
        if "tax_id" in d:
            changes["tax_id"] = str(d["tax_id"]).strip()[:40]
        if "taxpayer_type" in d:
            if d["taxpayer_type"] not in ("individual", "company"):
                raise services.Refused("Taxpayer type must be individual or company.", "invalid")
            changes["taxpayer_type"] = d["taxpayer_type"]
        if "method" in d:
            if d["method"] not in ("FIFO", "WAC"):
                raise services.Refused("Method must be FIFO or WAC.", "invalid")
            if d["method"] != ws.method and ws.method_locked_at is not None:
                raise services.Refused("The cost method is locked. The circular does not allow switching after first use.", "locked")
            changes["method"] = d["method"]
        if "deduct_fees" in d:
            changes["deduct_fees"] = _truth(d["deduct_fees"], "deduct_fees")
        if "carry_back_days" in d:
            n = _whole(d["carry_back_days"], "carry_back_days")
            if not 0 <= n <= 7:
                raise services.Refused("carry_back_days must be 0 to 7.", "invalid")
            changes["carry_back_days"] = n
        if "first_dollar_year" in d:
            changes["first_dollar_year"] = _whole(d["first_dollar_year"], "first_dollar_year")
        if "other_income_ngn" in d:
            v = dec_field(d, "other_income_ngn")
            if v < 0:
                raise services.Refused("Income cannot be negative.", "invalid")
            changes["other_income_ngn"] = v
        if "residence_state" in d:
            code = str(d["residence_state"] or "").upper()
            if code and code not in reference.STATES:
                raise services.Refused("Choose a Nigerian state or the FCT.", "invalid")
            changes["residence_state"] = code
        if "profile" in d:
            prof = str(d["profile"] or "")
            if prof and prof not in Workspace.Profile.values:
                raise services.Refused("Choose who these books are for.", "invalid")
            changes["profile"] = prof
        if "turnover_band" in d:
            band = str(d["turnover_band"] or "")
            if band and band not in reference.EINVOICING_BANDS:
                raise services.Refused("Choose a turnover band.", "invalid")
            changes["turnover_band"] = band
        if changes:
            Workspace.objects.filter(pk=ws.pk).update(**changes)
            audit.append(ws, request.user, "Changed workspace settings", {k: ("(changed)" if k == "tax_id" else v) for k, v in changes.items()})
            ws.refresh_from_db()
    return Response(services.to_json({
        "id": ws.pk, "name": ws.name, "role": role, "tax_id": ws.tax_id if role == "owner" else "", "taxpayer_type": ws.taxpayer_type,
        "method": ws.method, "method_locked": ws.method_locked_at is not None,
        "deduct_fees": ws.deduct_fees, "carry_back_days": ws.carry_back_days, "first_dollar_year": ws.first_dollar_year,
        "other_income_ngn": ws.other_income_ngn, "rules_reviewed": ws.rules_reviewed_by_id is not None,
        "rulepack": services.RULEPACK,
        "residence_state": ws.residence_state, "tax_office": reference.tax_office(ws.residence_state) if ws.residence_state else None,
        "profile": ws.profile, "turnover_band": ws.turnover_band, "einvoicing_timing": yearend.einvoicing_timing(ws.turnover_band),
        "signoff": _signoff_state(ws),
    }))


def _signoff_state(ws):
    """Where the filing pack stands, so the sign-off page can show it after a reload."""
    so = services._signoff(ws)
    return {"prepared_by": so.prepared_by.get_username() if so.prepared_by_id else None, "prepared_at": so.prepared_at,
            "fingerprint": so.prepared_fp[:12] if so.prepared_by_id else "",
            "approved_by": so.approved_by.get_username() if so.approved_by_id else None, "approved_at": so.approved_at, "locked": so.locked}


class WorkspaceAccountField(serializers.PrimaryKeyRelatedField):
    """Only this workspace's accounts can be chosen. Looking ids up across all workspaces would answer differently for
    another customer's account ("not in this workspace") than for no account at all, which tells a caller that it exists."""

    def get_queryset(self):
        ws = self.context.get("workspace")
        return Account.objects.filter(workspace=ws) if ws is not None else Account.objects.none()


class TransactionIn(serializers.ModelSerializer):
    account = WorkspaceAccountField(queryset=Account.objects.none())

    class Meta:
        model = Transaction
        fields = ["account", "occurred_on", "kind", "description", "reference", "asset", "units", "fiat_amount", "usd_amount",
                  "fee_usd", "counter_asset", "counter_units", "category", "label", "source", "source_ref", "own_rate",
                  "off_platform", "no_market_value", "nft_role", "connected_person", "market_usd", "fee_vat_usd"]


@api_view(["GET", "POST"])
@handled
def transactions(request, pk):
    ws, role = member(request, pk, roles=None)
    if request.method == "POST":
        if role != "owner":
            raise PermissionDenied("Only the owner can add transactions.")
        services.ensure_unlocked(ws)
        s = TransactionIn(data=request.data, context={"workspace": ws})
        s.is_valid(raise_exception=True)
        if s.validated_data["account"].workspace_id != ws.pk:
            raise services.Refused("That account is not in this workspace.", "scope")
        t = Transaction(workspace=ws, **s.validated_data)
        try:
            t.full_clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message_dict if hasattr(e, "error_dict") else e.messages)
        t.save()
        audit.append(ws, request.user, "Added a %s transaction" % t.kind, {"tx": t.pk})
        return Response(TransactionIn(t).data | {"id": t.pk}, status=201)
    qs = ws.transactions.select_related("account")
    return Response([{"id": t.pk, **TransactionIn(t).data} for t in qs])


@api_view(["GET"])
def review(request, pk):
    ws, _ = member(request, pk)
    items = services.review_items(ws)
    return Response(services.to_json({"items": items, "total_stake_ngn": services.total_stake(items)}))


@api_view(["POST"])
@handled
def review_batch(request, pk):
    ws, role = member(request, pk, roles=["owner", "accountant"])
    action = request.data.get("action")
    ids = request.data.get("ids")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids) or len(ids) > 500:
        raise services.Refused("Send ids as a list of up to 500 transaction ids.", "invalid")
    if role != "owner":
        raise PermissionDenied("Only the owner can change matches.")
    if action == "link_exact":
        return Response(services.batch_link_exact(ws, request.user, ids))
    if action == "categorise":
        note = str(request.data.get("note", "")).strip()
        rows = list(ws.transactions.filter(pk__in=ids, kind="bank_out"))
        with transaction.atomic():
            for t in rows:
                services.resolve(ws, request.user, t, note)
        return Response({"categorised": len(rows), "unknown_ids": sorted(set(ids) - {t.pk for t in rows})})
    raise services.Refused("action must be link_exact or categorise.", "invalid")


@api_view(["POST"])
@handled
def link_one(request, pk):
    ws, role = member(request, pk, roles=["owner"])
    try:
        sale = ws.transactions.get(pk=int(request.data.get("sale")))
        credit = ws.transactions.get(pk=int(request.data.get("credit")))
    except (Transaction.DoesNotExist, TypeError, ValueError):
        raise services.Refused("Send the sale and credit ids from this workspace.", "invalid")
    services.link(ws, request.user, sale, credit, _truth(request.data.get("accept_difference", False), "accept_difference"))
    return Response({"ok": True}, status=201)


@api_view(["GET"])
@handled
def sale_credits(request, pk, tx):
    ws, _ = member(request, pk, roles=["owner"])
    sale = ws.transactions.filter(pk=tx).first()
    if sale is None:
        raise NotFound("That sale is not in this workspace.")
    return Response(services.credit_candidates(ws, sale, show_all=request.query_params.get("all") == "1"))


@api_view(["POST"])
@handled
def reward_value(request, pk, tx):
    """Give a reward its dollar value on the day it became the person's, or mark that it had no market price that day."""
    ws, _ = member(request, pk, roles=["owner"], denied="Only the owner can change a transaction.")
    t = ws.transactions.filter(pk=tx, kind="reward").first()
    if t is None:
        raise NotFound("That reward is not in this workspace.")
    no_market = _truth(request.data.get("no_market_value", False), "no_market_value")
    usd = None if no_market else dec_field(request.data, "usd_amount")
    services.set_reward_value(ws, request.user, t, usd)
    return Response(services.to_json({"id": t.pk, "usd_amount": t.usd_amount, "no_market_value": t.no_market_value}))


@api_view(["GET"])
def gains(request, pk):
    ws, _ = member(request, pk)
    return Response(services.gains_report(ws))


@api_view(["GET"])
def rates(request, pk):
    ws, _ = member(request, pk)
    return Response(services.workspace_rates(ws))


@api_view(["GET"])
def balance_proof(request, pk):
    ws, _ = member(request, pk)
    return Response(services.to_json([
        {k: (v if k not in ("reason",) else (None if v is None else {"reason": v.reason, "note": v.note, "difference": v.difference, "by": v.by.get_username()})) for k, v in row.items()}
        for row in services.balance_proofs(ws)]))


def _account(ws, request):
    try:
        return ws.accounts.get(pk=int(request.data.get("account")), kind="bank")
    except (Account.DoesNotExist, TypeError, ValueError):
        raise services.Refused("Choose one of this workspace's bank accounts.", "invalid")


@api_view(["POST"])
@handled
def statement(request, pk):
    ws, _ = member(request, pk, roles=["owner"])
    acct = _account(ws, request)
    try:
        as_of = date.fromisoformat(str(request.data.get("as_of")))
    except ValueError:
        raise services.Refused("as_of must be a date such as 2026-12-07.", "invalid")
    closing = dec_field(request.data, "closing")
    if closing < 0:
        raise services.Refused("Enter the closing balance as zero or more.", "invalid")
    services.set_statement(ws, request.user, acct, as_of, closing)
    return Response({"ok": True})


@api_view(["POST"])
@handled
def explain(request, pk):
    # The owner explains a difference and the accountant attests the balance. If the accountant could do both, one person
    # would prepare and check the same figure (maker-checker, as for the filing pack).
    ws, _ = member(request, pk, roles=["owner"], denied="Only the account owner records why a balance differs. The accountant reviews it.")
    services.record_break_reason(ws, request.user, _account(ws, request), str(request.data.get("reason", "")), str(request.data.get("note", "")))
    return Response({"ok": True})


@api_view(["POST"])
@handled
def attest(request, pk):
    ws, role = member(request, pk)
    ids = request.data.get("accounts")
    if not isinstance(ids, list) or not ids:
        raise services.Refused("Send accounts as a list of account ids.", "invalid")
    accts = list(ws.accounts.filter(pk__in=ids, kind="bank"))
    if len(accts) != len(set(ids)):
        raise services.Refused("Some accounts are not in this workspace.", "invalid")
    return Response({"attested": services.attest(ws, request.user, role, accts)})


@api_view(["POST"])
@handled
def signoff(request, pk, step):
    ws, role = member(request, pk)
    if step == "prepare":
        return Response({"fingerprint": services.prepare(ws, request.user, role)})
    if step == "approve":
        security.require_fresh(request)
        services.approve(ws, request.user, role)
        return Response({"locked": True})
    if step == "reopen":
        security.require_fresh(request)
        services.reopen(ws, request.user, role, str(request.data.get("reason", "")))
        return Response({"locked": False})
    if step == "request-reopen":
        services.request_reopen(ws, request.user, role, str(request.data.get("reason", "")))
        return Response({"ok": True})
    raise NotFound()


@api_view(["POST"])
@handled
def confirm_rules(request, pk):
    ws, role = member(request, pk)
    services.confirm_rules(ws, request.user, role)
    return Response({"ok": True})


@api_view(["GET"])
def audit_log(request, pk):
    ws, _ = member(request, pk)
    rows = list(ws.audit.order_by("-seq")[:200])
    return Response({"verify": audit.verify(ws),
                     "entries": [{"seq": e.seq, "ts": e.ts, "actor": e.actor, "action": e.action, "hash": e.entry_hash[:12]} for e in rows]})


@api_view(["POST"])
@handled
def import_rates(request):
    """Load NAFEM rates (staff only). Rates feed every workspace's tax figures, so: a fresh password check, a
    record of every value added or changed (RateChange), and no change to a rate on a day that a locked, approved
    filing pack already relies on. The books must keep showing the figures that were approved (Nigeria Tax
    Administration Act 2025, s.31)."""
    security.require_staff(request, "load the NAFEM table")
    security.require_fresh(request)
    rows = request.data.get("rates") if isinstance(request.data, dict) else None
    if not isinstance(rows, list) or not rows or len(rows) > 5000:
        raise services.Refused("Send rates as a list of up to 5000 rows.", "invalid")
    clean = {}
    for r in rows:
        if not isinstance(r, dict):
            raise services.Refused("Each row must be an object with 'on' and 'naira_per_usd'.", "invalid")
        try:
            on = date.fromisoformat(str(r.get("on")))
        except (ValueError, AttributeError):
            raise services.Refused("Each row needs an ISO date in 'on'.", "invalid")
        v = dec_field(r, "naira_per_usd")
        if v <= 0:
            raise services.Refused("Rates must be positive.", "invalid")
        sub = r.get("is_substitute", False)
        clean[on] = (v, str(r.get("source", "unspecified"))[:120] or "unspecified", _truth(sub, "is_substitute"))
    existing = {x.on: x for x in NafemRate.objects.filter(on__in=list(clean))}
    changing = [on for on, (v, src, sub) in clean.items()
                if on in existing and (existing[on].naira_per_usd != v or existing[on].source != src or existing[on].is_substitute != sub)]
    locked_days = sorted(set(Transaction.objects.filter(occurred_on__in=changing, workspace__signoff__locked=True)
                             .values_list("occurred_on", flat=True)))
    if locked_days:
        raise services.Refused("These days are used by an approved, locked filing pack, so their rates cannot change: %s. "
                               "Reopen the pack first, or add a corrected rate as a separate note." % ", ".join(d.isoformat() for d in locked_days[:10]), "locked")
    with transaction.atomic():
        for on, (v, src, sub) in clean.items():
            old = existing.get(on)
            if old is not None and on not in changing:
                continue
            NafemRate.objects.update_or_create(on=on, defaults={"naira_per_usd": v, "source": src, "is_substitute": sub})
            RateChange.objects.create(on=on, old_rate=old.naira_per_usd if old else None, new_rate=v,
                                      old_source=old.source if old else "", new_source=src,
                                      by=request.user, by_username=request.user.get_username())
    return Response({"loaded": len(clean), "changed": len(changing), "unchanged": sum(1 for on in clean if on in existing and on not in changing)})


def _flag(v):
    return str(v).lower() in ("1", "true", "yes", "on")


@sensitive_post_parameters("password")
@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
@handled
def statement_import(request, pk):
    """Read a bank statement (PDF, CSV or Excel). Without commit=1 it only previews; with it, new rows are saved."""
    ws, role = member(request, pk, roles=["owner"], denied="Only the owner can import statements.")
    f = request.FILES.get("file")
    if f is None:
        raise services.Refused("Choose a statement file to import.", "invalid")
    if f.size > statements.MAX_BYTES:
        raise services.Refused("The file is larger than %d MB. Export a shorter period." % (statements.MAX_BYTES // 1024 // 1024), "too_large")
    acct = ws.accounts.filter(pk=request.data.get("account") or 0).first()
    if acct is None:
        raise services.Refused("Choose the account this statement belongs to.", "invalid")
    order = request.data.get("date_order")
    try:
        parsed = statements.read_statement(f.read(), request.data.get("password") or None, {"mdy": True, "dmy": False}.get(order))
    except statements.StatementError as e:
        return Response({"error": str(e), "code": e.code}, status=422)
    return Response(services.import_statement(ws, request.user, acct, parsed, _flag(request.data.get("commit")), _flag(request.data.get("include_possible"))))


@api_view(["GET", "POST"])
@handled
def debit_suggestions(request, pk):
    ws, role = member(request, pk, roles=["owner"], denied="Only the owner can categorise debits.")
    if request.method == "POST":
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids) or len(ids) > 500:
            raise services.Refused("Send ids as a list of up to 500 transaction ids.", "invalid")
        return Response(services.apply_debit_suggestions(ws, request.user, ids))
    return Response(services.debit_suggestions(ws))
