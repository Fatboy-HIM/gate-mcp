"""E-invoicing: the rules around invoices and the queue that hands them to an access point provider.

Nothing here talks to NRS or to a real provider. Sending goes through a provider object with one small
interface (`submit`, `update_payment`); today the only one is `FakeProvider`, used by tests and demos.
The real partner's adapter will be another class with the same two methods, so changing partner, or
Cee Ledger getting its own licence later, never touches the rest of this file.

Flow: draft -> ready (prepared) -> approved -> queued -> sent -> stamped (or rejected).
"""
import hashlib
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from taxengine import InvoiceError, Line, build_irn, check_invoice_number, invoice_totals

from . import audit
from .models import SENT_STATUSES, EInvoiceRecord, Invoice, InvoicePayment, OutboxJob
from .services import Refused, ensure_unlocked

MAX_ATTEMPTS = 5
BACKOFF_MINUTES = (1, 5, 15, 60, 240)


def _editable(invoice):
    if invoice.is_sent:
        raise Refused("This invoice has gone to NRS and can't be changed. Issue a credit or debit note instead.", "sent")


def recompute(invoice):
    """Work out line nets and invoice totals with the tax engine and store them. Drafts only."""
    _editable(invoice)
    lines = list(invoice.lines.all())
    try:
        totals = invoice_totals([Line(l.quantity, l.unit_price, l.vat_category, l.discount) for l in lines])
    except InvoiceError as e:
        raise Refused(str(e), "invalid_line") from None
    with transaction.atomic():
        for line, result in zip(lines, totals.lines):
            if line.net_amount != result.net:
                line.net_amount = result.net
                line.save(update_fields=["net_amount"])
        invoice.net_total, invoice.vat_total, invoice.payable_total = totals.net_total, totals.vat_total, totals.payable
        invoice.save(update_fields=["net_total", "vat_total", "payable_total"])
    return totals


def irn_for(invoice):
    ws = invoice.workspace
    if not ws.nrs_service_id:
        raise Refused("Add your NRS Service ID in e-invoicing settings first.", "no_service_id")
    try:
        return build_irn(invoice.number, ws.nrs_service_id, invoice.issue_date)
    except InvoiceError as e:
        raise Refused(str(e), "invalid_irn") from None


def mark_ready(ws, user, invoice):
    """The preparer says the invoice is complete. Checks what NRS will check, before anything is sent."""
    ensure_unlocked(ws)
    if invoice.workspace_id != ws.pk:
        raise Refused("This invoice belongs to another workspace.", "scope")
    _editable(invoice)
    try:
        check_invoice_number(invoice.number)
    except InvoiceError as e:
        raise Refused(str(e), "invalid_number") from None
    if not invoice.lines.exists():
        raise Refused("Add at least one line.", "no_lines")
    if invoice.buyer is not None and invoice.buyer.workspace_id != ws.pk:
        raise Refused("The buyer belongs to another workspace.", "scope")
    if invoice.corrects is not None:
        if invoice.corrects.workspace_id != ws.pk:
            raise Refused("The original invoice belongs to another workspace.", "scope")
        if invoice.corrects.status != Invoice.Status.STAMPED:
            raise Refused("A credit or debit note can only correct an invoice NRS has stamped.", "original_not_stamped")
    totals = recompute(invoice)
    if invoice.type_code == Invoice.Type.CREDIT_NOTE:
        already = Invoice.objects.filter(corrects=invoice.corrects, type_code=Invoice.Type.CREDIT_NOTE, status__in=["ready", "sent", "stamped"]).exclude(pk=invoice.pk)
        credited = already.aggregate(s=Sum("payable_total"))["s"] or Decimal("0")
        if credited + totals.payable > invoice.corrects.payable_total:
            raise Refused("Credit notes can't add up to more than the original invoice.", "over_credit")
    invoice.status = Invoice.Status.READY
    invoice.prepared_by = user
    invoice.approved_by = None
    invoice.save(update_fields=["status", "prepared_by", "approved_by"])
    audit.append(ws, user, "Marked invoice %s ready" % invoice.number, {"invoice": invoice.pk, "payable": totals.payable})
    return invoice


def approve(ws, user, invoice):
    """A second person checks the invoice before it goes out (maker-checker). Optional per workspace."""
    ensure_unlocked(ws)
    if invoice.status != Invoice.Status.READY:
        raise Refused("Only an invoice marked ready can be approved.", "not_ready")
    if invoice.prepared_by_id == user.pk:
        raise Refused("Someone other than the preparer has to approve it.", "self_approval")
    invoice.approved_by = user
    invoice.save(update_fields=["approved_by"])
    audit.append(ws, user, "Approved invoice %s" % invoice.number, {"invoice": invoice.pk})
    return invoice


def queue_submission(ws, user, invoice, require_approval=False):
    """Put the invoice in the outbox. Nothing leaves Cee Ledger until `run_outbox` runs with a provider."""
    ensure_unlocked(ws)
    if not ws.einvoicing_enabled:
        raise Refused("Turn on e-invoicing in settings first.", "not_enabled")
    if invoice.status != Invoice.Status.READY:
        raise Refused("Mark the invoice ready first.", "not_ready")
    if require_approval and invoice.approved_by_id is None:
        raise Refused("This workspace needs a second person to approve invoices before they go out.", "needs_approval")
    irn = irn_for(invoice)
    job, created = OutboxJob.objects.get_or_create(
        action=OutboxJob.Action.SUBMIT, key=irn,
        defaults={"workspace": ws, "invoice": invoice, "next_attempt_at": timezone.now()},
    )
    if not created and job.status == OutboxJob.Status.FAILED:
        # NRS refused it before and it has since been fixed and marked ready again: try once more
        job.status, job.attempts, job.last_error, job.next_attempt_at = OutboxJob.Status.PENDING, 0, {}, timezone.now()
        job.save()
        created = True
    if created:
        audit.append(ws, user, "Queued invoice %s for NRS" % invoice.number, {"invoice": invoice.pk, "irn": irn})
    return job


def amount_due(invoice):
    """What the buyer owes on an invoice: its total, less credit notes and plus debit notes that have gone to NRS.
    A note still in draft or waiting to be sent changes nothing yet."""
    adj = invoice.corrections.filter(status__in=SENT_STATUSES).order_by().values("type_code").annotate(s=Sum("payable_total"))
    by_type = {r["type_code"]: r["s"] or Decimal("0") for r in adj}
    return (invoice.payable_total - by_type.get(Invoice.Type.CREDIT_NOTE, Decimal("0"))
            + by_type.get(Invoice.Type.DEBIT_NOTE, Decimal("0")))


def link_payment(ws, user, invoice, credit, amount):
    """Record that a bank credit paid an invoice, fully or in part, and queue the payment update for NRS."""
    ensure_unlocked(ws)
    amount = Decimal(amount)
    if invoice.workspace_id != ws.pk or credit.workspace_id != ws.pk:
        raise Refused("Both must belong to this workspace.", "scope")
    if credit.kind != "bank_in" or credit.fiat_amount is None or credit.fiat_amount <= 0:
        raise Refused("Link an invoice to a bank credit.", "kind")
    if invoice.type_code != Invoice.Type.INVOICE:
        raise Refused("Only invoices are paid; credit and debit notes adjust them.", "kind")
    if amount <= 0:
        raise Refused("The amount must be more than zero.", "amount")
    used = InvoicePayment.objects.filter(credit=credit).aggregate(s=Sum("amount"))["s"] or Decimal("0")
    if used + amount > credit.fiat_amount:
        raise Refused("That bank credit has only %s left to apply." % (credit.fiat_amount - used), "over_credit")
    paid = invoice.payments.aggregate(s=Sum("amount"))["s"] or Decimal("0")
    due = amount_due(invoice)
    if paid + amount > due:
        raise Refused("That is more than the %s still owed on this invoice." % (due - paid), "over_payment")
    with transaction.atomic():
        InvoicePayment.objects.create(workspace=ws, invoice=invoice, credit=credit, amount=amount, by=user)
        paid += amount
        invoice.payment_status = Invoice.Payment.PAID if paid == due else Invoice.Payment.PARTLY_PAID
        invoice.save(update_fields=["payment_status"])
        if invoice.status == Invoice.Status.STAMPED:
            n = invoice.payments.count()
            OutboxJob.objects.get_or_create(
                action=OutboxJob.Action.UPDATE_PAYMENT, key="%s#%d" % (invoice.einvoice.irn, n),
                defaults={"workspace": ws, "invoice": invoice, "next_attempt_at": timezone.now()},
            )
        audit.append(ws, user, "Linked a bank credit to invoice %s" % invoice.number, {"invoice": invoice.pk, "credit": credit.pk, "amount": amount})


# ── what goes to the provider ──
def to_payload(invoice, irn):
    """The invoice in NRS's UBL-based JSON shape. Field names follow the partner documentation read so far
    (Interswitch's NRS e-invoicing docs); confirm them in the chosen partner's sandbox before going live."""
    ws, buyer = invoice.workspace, invoice.buyer
    payload = {
        "business_id": ws.nrs_business_id,
        "irn": irn,
        "issue_date": invoice.issue_date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "invoice_type_code": invoice.type_code,
        "document_currency_code": invoice.currency,
        "tax_currency_code": invoice.currency,
        "accounting_supplier_party": {
            "party_name": ws.name, "tin": ws.tax_id, "email": ws.business_email, "telephone": ws.business_phone,
            "postal_address": {"street_name": ws.street, "city_name": ws.city, "postal_zone": ws.postal_code, "country": ws.country},
        },
        "invoice_line": [
            {"description": l.description, "code": l.code, "invoiced_quantity": format(l.quantity.normalize(), "f"),
             "price_amount": format(l.unit_price, "f"), "discount_amount": format(l.discount, "f"),
             "line_extension_amount": format(l.net_amount, "f"), "vat_category": l.vat_category}
            for l in invoice.lines.all()
        ],
        "tax_total": {"tax_amount": format(invoice.vat_total, "f")},
        "legal_monetary_total": {
            "line_extension_amount": format(invoice.net_total, "f"),
            "tax_exclusive_amount": format(invoice.net_total, "f"),
            "tax_inclusive_amount": format(invoice.payable_total, "f"),
            "payable_amount": format(invoice.payable_total, "f"),
        },
    }
    if buyer is not None:
        payload["accounting_customer_party"] = {
            "party_name": buyer.name, "tin": buyer.tin, "email": buyer.email, "telephone": buyer.phone,
            "postal_address": {"street_name": buyer.street, "city_name": buyer.city, "postal_zone": buyer.postal_code, "country": buyer.country},
        }
    if invoice.corrects is not None:
        payload["billing_reference"] = [{"irn": invoice.corrects.einvoice.irn, "issue_date": invoice.corrects.issue_date.isoformat()}]
    return payload


@dataclass
class Result:
    ok: bool
    csid: str = ""
    qr_data: str = ""
    provider_ref: str = ""
    retry: bool = False            # True for a passing problem (timeout, NRS down); False when NRS says no
    error: dict = field(default_factory=dict)


class FakeProvider:
    """Stands in for the partner in tests and demos. Sends nothing anywhere."""
    name = "fake"

    def __init__(self, reject=None, fail_times=0):
        self.reject = reject or {}     # irn -> error dict, to act out an NRS rejection
        self.fail_times = fail_times   # act out a provider outage for the first N calls
        self.calls = []

    def submit(self, payload):
        self.calls.append(("submit", payload["irn"]))
        if self.fail_times > 0:
            self.fail_times -= 1
            return Result(ok=False, retry=True, error={"message": "provider unavailable"})
        if payload["irn"] in self.reject:
            return Result(ok=False, retry=False, error=self.reject[payload["irn"]])
        digest = hashlib.sha256(payload["irn"].encode()).hexdigest()
        return Result(ok=True, csid="FAKE-" + digest[:32], qr_data="FAKE-QR-" + digest[32:], provider_ref="fake-" + digest[:8])

    def update_payment(self, irn, status):
        self.calls.append(("update_payment", irn, status))
        return Result(ok=True)


def run_outbox(provider, now=None, limit=50):
    """Send what is due. Safe to run again at any time: a job that succeeded is never sent twice."""
    now = now or timezone.now()
    due = OutboxJob.objects.filter(status=OutboxJob.Status.PENDING, next_attempt_at__lte=now).select_related("invoice", "invoice__workspace")[:limit]
    for job in due:
        _run_one(provider, job, now)


def _run_one(provider, job, now):
    inv = job.invoice
    if job.action == OutboxJob.Action.SUBMIT:
        if inv.status == Invoice.Status.READY:
            inv.status = Invoice.Status.SENT
            inv.save(update_fields=["status"])
        result = provider.submit(to_payload(inv, job.key))
    else:
        result = provider.update_payment(inv.einvoice.irn, inv.payment_status)
    job.attempts += 1
    with transaction.atomic():
        if result.ok:
            job.status, job.last_error = OutboxJob.Status.DONE, {}
            if job.action == OutboxJob.Action.SUBMIT:
                EInvoiceRecord.objects.create(
                    invoice=inv, irn=job.key, provider=provider.name, csid=result.csid, qr_data=result.qr_data,
                    provider_ref=result.provider_ref, submitted_at=now, stamped_at=now,
                )
                inv.status = Invoice.Status.STAMPED
                inv.save(update_fields=["status"])
                audit.append(inv.workspace, "system", "NRS stamped invoice %s" % inv.number, {"invoice": inv.pk, "irn": job.key, "provider": provider.name})
        elif result.retry and job.attempts < MAX_ATTEMPTS:
            job.last_error = result.error
            job.next_attempt_at = now + timedelta(minutes=BACKOFF_MINUTES[job.attempts - 1])
        else:
            job.status, job.last_error = OutboxJob.Status.FAILED, result.error
            if job.action == OutboxJob.Action.SUBMIT:
                # NRS said no, or the provider stayed down: nothing was stamped, so the invoice can be fixed and re-sent
                Invoice.objects.filter(pk=inv.pk).update(status=Invoice.Status.REJECTED)
                audit.append(inv.workspace, "system", "NRS did not accept invoice %s" % inv.number, {"invoice": inv.pk, "irn": job.key, "error": result.error})
        job.save()
