"""Endpoints added on 28 Dec 2026: withholding receipts, the year-end filing checklist, reference lists (SEC status, state tax
offices, e-invoicing dates), the data protection evidence pack and CBN rate files. Checks follow views.py: membership first, then
role, then services."""
import re
from datetime import date, datetime

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, parser_classes
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from . import reference, security, services, summary, yearend
from .models import NafemRate, RateChange, Transaction
from .views import dec_field, handled, member

MAX_RATE_FILE = 2 * 1024 * 1024


def _date(raw, name, required=True):
    if raw in (None, ""):
        if required:
            raise services.Refused("Give the %s as a date such as 2026-11-30." % name, "invalid")
        return None
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        raise services.Refused("Give the %s as a date such as 2026-11-30." % name, "invalid") from None


# ── withholding receipts ──
@api_view(["GET"])
def wht_check(request, pk):
    """Each sale where a platform should have withheld 1%, with its receipt or the lack of one, and the year totals."""
    ws, _ = member(request, pk)
    g = services.gains_report(ws)
    rows = [d for d in g.get("disposals", []) if d.get("expected_wht_ngn") not in (None, "0.00") or d.get("wht_receipt")]
    years = [{"year": y["year"], "expected_wht_ngn": y.get("expected_wht_ngn"), "claimable_wht_ngn": y.get("claimable_wht_ngn"),
              "wht_missing_proof": y.get("wht_missing_proof"), "wht_check": y.get("wht_check")} for y in g.get("years", [])]
    return Response({"blocked": g["blocked"], "rows": rows, "years": years,
                     "rule": "Tax withheld is credited against your year's tax only when you hold the receipt for it, even if the "
                             "platform has not yet paid it over (WHT Regulations 2024 reg. 8(3); Circular 2026/21 para 9.4(4))."})


@api_view(["POST", "DELETE"])
@handled
def wht_receipt(request, pk, tx):
    ws, _ = member(request, pk, roles=["owner"], denied="Only the owner can change the books.")
    t = ws.transactions.filter(pk=tx).first()
    if t is None:
        raise NotFound("That sale is not in this workspace.")
    if request.method == "DELETE":
        services.remove_wht_receipt(ws, request.user, t)
        return Response(status=204)
    d = request.data
    data = {
        "receipt_number": str(d.get("receipt_number", "")).strip()[:60],
        "receipt_date": _date(d.get("receipt_date"), "receipt date"),
        "payer_name": str(d.get("payer_name", "")).strip()[:200],
        "payer_tin": str(d.get("payer_tin", "")).strip()[:40],
        "amount_ngn": dec_field(d, "amount_ngn"),
        "period": str(d.get("period", "")).strip()[:20],
        "remitted_on": _date(d.get("remitted_on"), "remittance date", required=False),
        "kept_at": str(d.get("kept_at", "")).strip()[:200],
    }
    r = services.save_wht_receipt(ws, request.user, t, data)
    return Response(services.to_json(services.wht_receipt_json(r)), status=201)


# ── the filing checklist ──
@api_view(["GET"])
@handled
def filing_checklist(request, pk):
    ws, _ = member(request, pk)
    raw = request.query_params.get("year")
    if raw and not re.fullmatch(r"[0-9]{4}", raw):
        raise services.Refused("Choose a year between 2015 and 2100.", "invalid")
    year = int(raw) if raw else timezone.localdate().year
    if not 2015 <= year <= 2100:
        raise services.Refused("Choose a year between 2015 and 2100.", "invalid")
    return Response(yearend.filing_checklist(ws, year))


# ── reference lists ──
@api_view(["GET"])
def reference_lists(request):
    return Response(services.to_json({
        "platforms": list(reference.PLATFORMS.values()), "sec_checked_on": reference.SEC_CHECKED_ON,
        "states": list(reference.STATES.values()), "states_checked_on": reference.STATES_CHECKED_ON,
        "residence_rule": reference.RESIDENCE_RULE,
        "einvoicing": {k: yearend.einvoicing_timing(k) for k in reference.EINVOICING_BANDS},
    }))


# ── the data protection evidence pack (staff) ──
@api_view(["GET"])
@handled
def ndpa_evidence(request):
    security.require_staff(request, "export the data protection evidence")
    security.require_fresh(request)
    since = request.query_params.get("from")
    until = request.query_params.get("to")
    tz = timezone.get_current_timezone()
    s = datetime.combine(_date(since, "start date"), datetime.min.time(), tz) if since else None
    u = datetime.combine(_date(until, "end date"), datetime.max.time(), tz) if until else None
    return Response(yearend.ndpa_evidence(s, u))


@api_view(["GET"])
def data_locations(request):
    return Response(yearend.data_locations())


# ── CBN rate files (staff) ──
@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
@handled
def import_rate_file(request):
    """Read a CBN rates export and load it through the same rules as the rates API: staff only, a fresh password, a record of
    every change, and no change to a day a locked filing pack relies on. With preview=true nothing is saved."""
    security.require_staff(request, "load the official rates")
    security.require_fresh(request)
    f = request.FILES.get("file")
    if f is None:
        raise services.Refused("Choose the CBN rates file to upload.", "invalid")
    if f.size > MAX_RATE_FILE:
        raise services.Refused("The file is larger than 2 MB. Export a shorter date range.", "invalid")
    try:
        rows, layout = yearend.parse_cbn_rates(f.read(), f.name)
    except yearend.RateFileError as e:
        raise services.Refused(str(e), "invalid") from None
    existing = {x.on: x for x in NafemRate.objects.filter(on__in=[r["on"] for r in rows])}
    changing = [r["on"] for r in rows if r["on"] in existing and existing[r["on"]].naira_per_usd != r["naira_per_usd"]]
    gaps = yearend.missing_weekdays([r["on"] for r in rows] + list(NafemRate.objects.filter(
        on__gte=rows[0]["on"], on__lte=rows[-1]["on"]).values_list("on", flat=True)))
    summary = {"layout": layout, "rows": len(rows), "first": rows[0]["on"], "last": rows[-1]["on"], "changes": changing,
               "new": sum(1 for r in rows if r["on"] not in existing), "missing_weekdays": gaps,
               "missing_note": "Weekdays with no rate. Check each against CBN's page: it may be a public holiday, or a day the file left out."}
    if str(request.data.get("preview", "")).lower() in ("1", "true", "yes"):
        return Response(services.to_json(summary | {"saved": False}))
    locked = sorted(set(Transaction.objects.filter(occurred_on__in=changing, workspace__signoff__locked=True).values_list("occurred_on", flat=True)))
    if locked:
        raise services.Refused("These days are used by an approved, locked filing pack, so their rates cannot change: %s."
                               % ", ".join(d.isoformat() for d in locked[:10]), "locked")
    with transaction.atomic():
        for r in rows:
            old = existing.get(r["on"])
            if old is not None and r["on"] not in changing:
                continue
            NafemRate.objects.update_or_create(on=r["on"], defaults={"naira_per_usd": r["naira_per_usd"], "source": r["source"], "is_substitute": False})
            RateChange.objects.create(on=r["on"], old_rate=old.naira_per_usd if old else None, new_rate=r["naira_per_usd"],
                                      old_source=old.source if old else "", new_source=r["source"],
                                      by=request.user, by_username=request.user.get_username())
    return Response(services.to_json(summary | {"saved": True}))


# ── the Home screen ──
@api_view(["GET"])
@handled
def home(request, pk):
    """Money in and out by month, proof of funds, accounts, holdings at cost and the year's draft tax, for one calendar year."""
    ws, _ = member(request, pk)
    raw = request.query_params.get("year")
    if raw and not re.fullmatch(r"[0-9]{4}", raw):
        raise services.Refused("Choose a year between 2015 and 2100.", "invalid")
    year = int(raw) if raw else (summary.years_with_rows(ws) or [timezone.localdate().year])[-1]
    if not 2015 <= year <= 2100:
        raise services.Refused("Choose a year between 2015 and 2100.", "invalid")
    return Response(summary.home_summary(ws, year))
