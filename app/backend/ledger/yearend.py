"""Year-end work: the filing checklist, the data protection audit evidence pack, and reading CBN rate files.

Filing checklist. The Nigeria Tax Administration Act 2025 s.13(1) requires an individual to file a return "in each year of
assessment and without notice or demand", but the Act states no day. State tax offices announce 31 March of the following
year (LIRS did so for 2025 returns, citing ss.13 and 14(3)), so the checklist shows that date as the office's announced deadline,
not as a section of the Act. Late filing costs ₦100,000 for the first month and ₦50,000 for each month after (NTAA s.101).

Data protection evidence. The NDPC's GAID 2025 Art. 7(c) and 10 require data controllers and processors of major importance in
the higher tiers to file a Compliance Audit Return by 31 March each year, through a licensed Data Protection Compliance
Organisation (Art. 10(14)). The audit looks at records of processing (Art. 13(3)), consent (Art. 17(6), 18(2)), data subject
requests (Art. 7(s)-(u)), breaches (Art. 33(1)), security testing (Art. 29(2)) and retention and deletion (Art. 21(2), 38).
This module gathers what Cee Ledger itself records under each heading. It does not file anything.

CBN rates. The official rate is the NFEM rate, "derived at Volume Weighted Average and stands as the official exchange rate for
the day" (CBN, rates/ExchRateByCurrency.html). That page exports Date | NFEM Rate (N/US$) | Highest | Lowest | Closing | Simple
average | turnover columns. CBN's older page exports Date | Currency | Buying | Central | Selling; there the Central rate is
taken for US dollars, and each row says so in its source.
"""
import csv
import io
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone

from . import retention, services
from .models import (
    AuditEntry, BreachRecord, DataRequest, Membership, NafemRate, Party, Profile, SecurityEvent, Transaction, WhtReceipt, Workspace,
)
from .reference import EINVOICING_BANDS, EINVOICING_SOURCE, RESIDENCE_RULE, tax_office

LATE_FILING = "₦100,000 for the first month late and ₦50,000 for each month after (NTAA 2025 s.101)."


def filing_deadline(year):
    return date(year + 1, 3, 31)


# ── the filing checklist ──
def filing_checklist(ws, year, today=None):
    """What still stands between the books and a return for the year. Each item says whether it is done, what is left, and
    why it matters. Nothing here files a return: filing is the person's own act."""
    today = today or timezone.localdate()
    report = services.gains_report(ws)
    txs = list(ws.transactions.filter(occurred_on__year=year).select_related("account"))
    items = []

    def add(key, title, ok, detail, why, count=None, severity="block"):
        items.append({"key": key, "title": title, "done": bool(ok), "detail": detail, "why": why, "count": count,
                      "severity": "done" if ok else severity})

    add("tax_id", "Tax ID entered", bool(ws.tax_id), "" if ws.tax_id else "Add your tax ID in Settings.",
        "Platforms must ask for a valid tax ID, and the return carries it (Circular 2026/21 para 12.0).")
    office = tax_office(ws.residence_state) if ws.residence_state else None
    if ws.taxpayer_type == "individual":
        add("state", "State of residence on 1 January", bool(office),
            ("Your return goes to %s." % office["office"]) if office else "Choose your state in Settings.", RESIDENCE_RULE)
    years = {str(y["year"]): y for y in report.get("years", [])}
    year_missing = [d for d in report.get("missing_rates", []) if str(d).startswith(str(year))]
    add("rates", "Official CBN rate for every trade date", not year_missing,
        "%d dates have no official rate." % len(year_missing) if year_missing else "",
        "Tax figures use the CBN (NFEM) rate for the day (Circular 2026/21 para 9.1.2; NTA 2025 s.20(4)).", len(year_missing))
    review = services.review_items(ws)
    unmatched = [i for i in review if i["type"] == "sale" and str(i["when"]).startswith(str(year))]
    add("unmatched", "Every P2P sale linked to its bank credit", not unmatched,
        "%d sales have no bank credit linked." % len(unmatched) if unmatched else "",
        "A sale with no matching credit is the first thing a tax officer asks about.", len(unmatched))
    details = [p for p in report.get("problems", []) if any(t.pk == p["tx"] for t in txs)]
    add("details", "Every swap, reward and gift has its dollar value", not details,
        "%d rows need a value." % len(details) if details else "",
        "Swaps and rewards are valued at their dollar market value on the day (paras 9.3.2, 9.6).", len(details))
    basis = [i for i in review if i["type"] == "basis" and str(i["when"]).startswith(str(year))]
    add("basis", "Every sale has a purchase on record", not basis,
        "%d sales have units with no purchase on record." % len(basis) if basis else "",
        "Without a purchase the cost is unknown, so the whole sale would count as gain.", len(basis))
    y = years.get(str(year))
    missing_proof = y["wht_missing_proof"] if y else 0
    add("wht", "A receipt for each 1% withheld", missing_proof == 0,
        "%d sales have no withholding receipt." % missing_proof if missing_proof else "",
        "Tax withheld is credited only with the receipt (WHT Regulations 2024 reg. 8; Circular 2026/21 para 9.4(4)).",
        missing_proof, severity="warn")
    so = services._signoff(ws)
    add("signoff", "Accountant has approved the filing pack", so.locked and so.approved_by_id is not None,
        "" if so.locked else "Prepare and approve the pack on the Sign-off page.",
        "The approved pack is the record of what was filed (NTAA 2025 s.31).", severity="warn")
    deadline = filing_deadline(year)
    left = (deadline - today).days
    return services.to_json({
        "year": year, "deadline": deadline, "days_left": left, "late": left < 0,
        "deadline_note": "31 March is the date state tax offices announce; the Nigeria Tax Administration Act 2025 s.13 sets no day.",
        "late_penalty": LATE_FILING, "tax_office": office, "residence_rule": RESIDENCE_RULE,
        "ready": all(i["done"] for i in items if i["severity"] != "warn"),
        "items": items, "year_figures": y,
    })


# ── e-invoicing timing ──
def einvoicing_timing(band):
    b = EINVOICING_BANDS.get(band)
    if not b:
        return None
    return {"band": band, **b, "source": EINVOICING_SOURCE, "secondary": True}


# ── the data protection audit evidence pack ──
def data_locations():
    """Where personal data is held, as the operator configures it (settings.DATA_LOCATIONS). Nothing is assumed: a location
    nobody has filled in shows as "not set", so the pack never claims data is in Nigeria unless someone has said so."""
    return [dict(row) for row in getattr(settings, "DATA_LOCATIONS", [])]


def ndpa_evidence(since=None, until=None):
    """Counts and records for a Compliance Audit Return, from what the app itself keeps. Personal details are counted,
    not listed: the DPCO sees what is held and how it is protected, not the people."""
    now = timezone.now()
    until = until or now
    since = since or (until - timedelta(days=366))
    User = get_user_model()
    profiles = Profile.objects.all()
    data_held = [
        {"category": "Accounts (username, password hash)", "records": User.objects.filter(is_active=True).count(), "protection": "Argon2 password hashing"},
        {"category": "Verified email addresses", "records": profiles.exclude(email_verified_at=None).count(), "protection": "Stored on the user record"},
        {"category": "Phone numbers", "records": profiles.exclude(phone="").count(), "protection": "Encrypted at rest"},
        {"category": "Two-factor secrets", "records": profiles.exclude(mfa_enabled_at=None).count(), "protection": "Encrypted at rest"},
        {"category": "Workspace tax IDs", "records": Workspace.objects.exclude(tax_id="").count(), "protection": "Encrypted at rest"},
        {"category": "Buyers on invoices (name, tax ID, contact)", "records": Party.objects.count(), "protection": "Tax ID encrypted at rest"},
        {"category": "Transactions (financial records)", "records": Transaction.objects.count(), "protection": "Kept for the tax period (NTAA s.31(5))"},
        {"category": "Withholding receipts", "records": WhtReceipt.objects.count(), "protection": "Platform tax ID encrypted at rest"},
        {"category": "Sign-in and security events", "records": SecurityEvent.objects.count(),
         "protection": "Kept %d days" % settings.SECURITY_LOG_DAYS},
    ]
    reqs = DataRequest.objects.filter(created_at__gte=since, created_at__lte=until)
    late = [r for r in reqs if r.due_on and ((r.closed_at and r.closed_at.date() > r.due_on) or (not r.closed_at and r.due_on < now.date()))]
    breaches = BreachRecord.objects.filter(aware_at__gte=since, aware_at__lte=until)
    breach_rows = []
    for b in breaches:
        hours = round((b.ndpc_notified_at - b.aware_at).total_seconds() / 3600, 1) if b.ndpc_notified_at else None
        breach_rows.append({"id": b.pk, "title": b.title, "aware_at": b.aware_at, "risk": b.risk, "ndpc_notified_at": b.ndpc_notified_at,
                            "hours_to_notify": hours, "within_72_hours": hours is not None and hours <= 72, "late_reason": b.late_reason,
                            "people_notified_at": b.people_notified_at, "closed_at": b.closed_at})
    events = SecurityEvent.objects.filter(at__gte=since, at__lte=until).values("kind").annotate(n=Count("id")).order_by("kind")
    access = Membership.objects.select_related("workspace")
    staff = User.objects.filter(is_staff=True, is_active=True)
    staff_rows = [{"username": u.get_username(), "two_factor": Profile.objects.filter(user=u).exclude(mfa_enabled_at=None).exists()} for u in staff]
    erasures = reqs.filter(kind="erasure")
    return services.to_json({
        "period": {"from": since, "to": until}, "generated_at": now,
        "basis": ("Evidence for the NDPC Compliance Audit Return (GAID 2025 Art. 10), due by 31 March through a licensed DPCO for "
                  "the higher tiers (Art. 7(c), 10(14)). This pack is evidence for the auditor, not the return itself."),
        "records_of_processing": {"data_held": data_held, "locations": data_locations()},
        "consent": {"lawful_bases": ["Contract", "Legal obligation", "Legitimate interest"], "consent_records": 0,
                    "note": "The privacy notice relies on contract, legal obligation and legitimate interest, not consent, and the app "
                            "sets no cookie that needs consent. So there are no consent records to show."},
        "data_subject_requests": {
            "total": reqs.count(),
            "by_kind": list(reqs.values("kind").annotate(n=Count("id")).order_by("kind")),
            "open": reqs.filter(status="open").count(), "answered_late": len(late),
            "reply_target_days": settings.DATA_REQUEST_REPLY_DAYS,
        },
        "deletions": {
            "erasure_requests": erasures.count(), "erasures_done": erasures.filter(status="done").count(),
            "erased_accounts": User.objects.filter(username__startswith="erased-").count(),
            "workspaces_due_for_destruction": len(retention.due_for_destruction()),
            "on_legal_hold": Workspace.objects.filter(legal_hold=True).count(),
        },
        "breaches": {"total": len(breach_rows), "notified_within_72_hours": sum(1 for b in breach_rows if b["within_72_hours"]),
                     "records": breach_rows},
        "access": {
            "staff": staff_rows, "staff_without_two_factor": sum(1 for s in staff_rows if not s["two_factor"]),
            "accountant_access": access.filter(role="accountant").count(),
            "accountant_access_revoked": access.filter(role="accountant", revoked=True).count(),
            "accountant_access_with_end_date": access.filter(role="accountant", access_ends__isnull=False).count(),
            "security_events": list(events),
            "audit_entries": AuditEntry.objects.filter(seq__gte=1).count(),
        },
        "not_covered": [
            "Data protection impact assessments (GAID Art. 28): keep them outside the app and attach them.",
            "Security testing reports (GAID Art. 29(2)): attach the latest test.",
            "Contracts with processors, which must state where data is processed (GAID Art. 34(2)(f)).",
        ],
    })


# ── CBN rate files ──
class RateFileError(ValueError):
    """A file that can't be read as CBN rates. The message is safe to show a person."""


_NUM = re.compile(r"^-?[\d,]*\.?\d+$")


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v))
    s = str(v).strip().replace("₦", "").replace(" ", "")
    if not s or not _NUM.match(s):
        return None
    try:
        return Decimal(s.replace(",", ""))
    except InvalidOperation:
        return None


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%d.%m.%Y")


def _day(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def _norm(h):
    return re.sub(r"[^a-z]", "", str(h or "").lower())


MAX_RATE_ROWS = 10000


def _rows_from_bytes(raw, filename):
    name = (filename or "").lower()
    if name.endswith(".xlsx") or raw[:2] == b"PK":
        # The same guards as bank statements: an xlsx is a zip, so refuse one that unpacks far beyond its size, and stop
        # reading after a set number of rows. A rates file covers at most a few thousand days.
        import zipfile
        from .statements import MAX_XLSX_UNPACKED
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                infos = z.infolist()
                if len(infos) > 500 or sum(i.file_size for i in infos) > MAX_XLSX_UNPACKED:
                    raise RateFileError("This Excel file is too large to read safely. Export a shorter date range.")
        except zipfile.BadZipFile:
            raise RateFileError("This Excel file couldn't be opened.") from None
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception:
            raise RateFileError("This Excel file couldn't be opened.") from None
        try:
            ws = wb.worksheets[0]
            rows = [list(r) for _, r in zip(range(MAX_RATE_ROWS + 1), ws.iter_rows(values_only=True))]
        finally:
            wb.close()
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        rows = [r for _, r in zip(range(MAX_RATE_ROWS + 1), csv.reader(io.StringIO(text)))]
    if len(rows) > MAX_RATE_ROWS:
        raise RateFileError("This file has more than %d rows. Export a shorter date range." % MAX_RATE_ROWS)
    return rows


def parse_cbn_rates(raw, filename=""):
    """Read a CBN rates export (CSV or Excel). Returns (rows, layout) where rows are {"on", "naira_per_usd", "source"}.

    Two layouts are known: the NFEM page (a "NFEM Rate" column) and the older page (Currency, Buying, Central, Selling). Rows
    for other currencies are skipped. Anything else is refused rather than guessed."""
    table = _rows_from_bytes(raw, filename)
    header_at, cols = None, None
    for i, row in enumerate(table[:30]):
        names = [_norm(c) for c in row]
        if "date" in names and (any("nfem" in n and "rate" in n and "turnover" not in n for n in names)
                                or any(n.startswith("central") for n in names)):
            header_at, cols = i, names
            break
    if header_at is None:
        raise RateFileError("This doesn't look like a CBN rates export. It needs a Date column and an NFEM Rate or Central column.")
    di = cols.index("date")
    central = next((i for i, n in enumerate(cols) if n.startswith("central")), None)
    if central is not None:
        layout, vi = "older page, Central rate", central
        ci = cols.index("currency") if "currency" in cols else None
    else:
        layout = "NFEM page, NFEM rate"
        vi = next(i for i, n in enumerate(cols) if "nfem" in n and "rate" in n and "turnover" not in n)
        ci = None
    source = "CBN %s" % layout
    out, seen = [], set()
    for row in table[header_at + 1:]:
        if not row or di >= len(row) or vi >= len(row):
            continue
        if ci is not None and ci < len(row):
            cur = _norm(row[ci])
            if cur not in ("usd", "usdollar", "usdollars", "dollar", "dollars"):
                continue
        on, v = _day(row[di]), _num(row[vi])
        if on is None and v is None:
            continue
        if on is None or v is None or v <= 0:
            raise RateFileError("Row %d has a date or rate that can't be read." % (table.index(row) + 1))
        if on in seen:
            raise RateFileError("%s appears twice in the file." % on.isoformat())
        seen.add(on)
        out.append({"on": on, "naira_per_usd": v, "source": source})
    if not out:
        raise RateFileError("No US dollar rates were found in the file.")
    return sorted(out, key=lambda r: r["on"]), layout


def missing_weekdays(days, first=None, last=None):
    """Weekdays between the first and last day with no rate. A gap may be a public holiday (no NFEM trading) or a day the
    file left out; the app lists them for a person to check rather than filling them."""
    days = sorted(set(days))
    if not days:
        return []
    first, last = first or days[0], last or days[-1]
    have, out, d = set(days), [], first
    while d <= last:
        if d.weekday() < 5 and d not in have:
            out.append(d)
        d += timedelta(days=1)
    return out
