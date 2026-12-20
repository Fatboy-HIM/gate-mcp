from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from ledger import audit
from ledger.einvoicing import FakeProvider, approve, link_payment, mark_ready, queue_submission, recompute, run_outbox, to_payload
from ledger.models import EInvoiceRecord, Invoice, InvoiceLine, Item, OutboxJob, Party
from ledger.services import Refused
from .conftest import mk


@pytest.fixture
def seller(ws):
    ws.nrs_service_id = "94ND90NR"
    ws.nrs_business_id = "biz-123"
    ws.einvoicing_enabled = True
    ws.tax_id = "12345678-0001"
    ws.street, ws.city, ws.state = "12 Allen Avenue", "Ikeja", "Lagos"
    ws.save()
    return ws


@pytest.fixture
def buyer(seller):
    return Party.objects.create(workspace=seller, kind="business", name="XYZ Enterprises", tin="23456789-0001", city="Abuja")


def draft(ws, buyer, number="INV0001", lines=(("Design work", "2", "50000", "standard"),), **kw):
    inv = Invoice.objects.create(workspace=ws, number=number, buyer=buyer, issue_date=date(2026, 12, 19), **kw)
    for i, (desc, qty, price, cat) in enumerate(lines, start=1):
        InvoiceLine.objects.create(invoice=inv, position=i, description=desc, quantity=D(qty), unit_price=D(price), vat_category=cat)
    return inv


def stamp(ws, user, inv, provider=None):
    mark_ready(ws, user, inv)
    queue_submission(ws, user, inv)
    run_outbox(provider or FakeProvider())
    inv.refresh_from_db()
    return inv


# ── what the database refuses ──
def test_business_buyer_needs_a_tin_but_a_consumer_does_not(seller):
    with pytest.raises(IntegrityError), transaction.atomic():
        Party.objects.create(workspace=seller, kind="business", name="No TIN Ltd")
    Party.objects.create(workspace=seller, kind="consumer", name="Walk-in customer")


def test_buyer_tin_is_encrypted_at_rest(buyer):
    from django.db import connection
    with connection.cursor() as c:
        c.execute("select tin from ledger_party where id = %s", [buyer.pk])
        stored = c.fetchone()[0]
    assert stored.startswith("enc1:") and "23456789" not in stored
    assert Party.objects.get(pk=buyer.pk).tin == "23456789-0001"


def test_invoice_numbers_are_unique_per_workspace(seller, buyer):
    draft(seller, buyer, "INV0001")
    with pytest.raises(IntegrityError), transaction.atomic():
        draft(seller, buyer, "INV0001")


def test_credit_note_must_point_to_an_invoice_and_an_invoice_must_not(seller, buyer):
    original = draft(seller, buyer, "INV0001")
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.create(workspace=seller, number="CN0001", type_code="380", issue_date=date(2026, 12, 20))
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.create(workspace=seller, number="INV0002", corrects=original, issue_date=date(2026, 12, 20))


@pytest.mark.parametrize("kw", [dict(quantity=D("0")), dict(unit_price=D("-1")), dict(discount=D("-1")), dict(description="")])
def test_line_constraints(seller, buyer, kw):
    inv = draft(seller, buyer)
    base = dict(invoice=inv, description="x", quantity=D("1"), unit_price=D("1"))
    base.update(kw)
    with pytest.raises(IntegrityError), transaction.atomic():
        InvoiceLine.objects.create(**base)


def test_due_date_cannot_come_before_issue_date(seller, buyer):
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.create(workspace=seller, number="INV0009", issue_date=date(2026, 12, 19), due_date=date(2026, 12, 18))


def test_item_price_cannot_be_negative(seller):
    with pytest.raises(IntegrityError), transaction.atomic():
        Item.objects.create(workspace=seller, name="Consulting", unit_price=D("-5"))


# ── totals and the ready check ──
def test_recompute_uses_the_tax_engine(seller, buyer):
    inv = draft(seller, buyer, lines=[("Design", "2", "50000", "standard"), ("Books", "3", "1000", "zero_rated")])
    recompute(inv)
    inv.refresh_from_db()
    assert (inv.net_total, inv.vat_total, inv.payable_total) == (D("103000.00"), D("7500.00"), D("110500.00"))
    assert [l.net_amount for l in inv.lines.all()] == [D("100000.00"), D("3000.00")]


def test_mark_ready_refuses_a_number_that_would_break_the_irn(seller, buyer, users):
    inv = draft(seller, buyer, "INV-0001")
    with pytest.raises(Refused) as e:
        mark_ready(seller, users[0], inv)
    assert e.value.code == "invalid_number"


def test_mark_ready_refuses_an_empty_invoice(seller, buyer, users):
    inv = Invoice.objects.create(workspace=seller, number="INV0005", buyer=buyer, issue_date=date(2026, 12, 19))
    with pytest.raises(Refused):
        mark_ready(seller, users[0], inv)


def test_preparer_cannot_approve_their_own_invoice(seller, buyer, users):
    jessie, adaeze, _ = users
    inv = draft(seller, buyer)
    mark_ready(seller, jessie, inv)
    with pytest.raises(Refused):
        approve(seller, jessie, inv)
    approve(seller, adaeze, inv)
    inv.refresh_from_db()
    assert inv.approved_by == adaeze
    with pytest.raises(IntegrityError), transaction.atomic():  # and the database agrees
        Invoice.objects.filter(pk=inv.pk).update(approved_by=jessie)


def test_workspace_can_require_approval_before_sending(seller, buyer, users):
    inv = draft(seller, buyer)
    mark_ready(seller, users[0], inv)
    with pytest.raises(Refused) as e:
        queue_submission(seller, users[0], inv, require_approval=True)
    assert e.value.code == "needs_approval"


# ── sending through the outbox, with the fake provider ──
def test_nothing_is_queued_until_e_invoicing_is_switched_on(ws, users):
    b = Party.objects.create(workspace=ws, kind="consumer", name="Walk-in")
    inv = draft(ws, b)
    mark_ready(ws, users[0], inv)
    with pytest.raises(Refused) as e:
        queue_submission(ws, users[0], inv)
    assert e.value.code == "not_enabled"


def test_a_stamped_invoice_gets_its_irn_csid_and_qr(seller, buyer, users):
    inv = stamp(seller, users[0], draft(seller, buyer))
    assert inv.status == "stamped"
    rec = inv.einvoice
    assert rec.irn == "INV0001-94ND90NR-20261219"
    assert rec.csid.startswith("FAKE-") and rec.qr_data.startswith("FAKE-QR-")
    assert audit.verify(seller)["intact"]


def test_queueing_twice_sends_once(seller, buyer, users):
    inv = draft(seller, buyer)
    mark_ready(seller, users[0], inv)
    queue_submission(seller, users[0], inv)
    queue_submission(seller, users[0], inv)
    p = FakeProvider()
    run_outbox(p)
    run_outbox(p)
    assert p.calls == [("submit", "INV0001-94ND90NR-20261219")]
    assert OutboxJob.objects.count() == 1


def test_a_provider_outage_is_retried_with_a_wait(seller, buyer, users):
    inv = draft(seller, buyer)
    mark_ready(seller, users[0], inv)
    job = queue_submission(seller, users[0], inv)
    p = FakeProvider(fail_times=1)
    run_outbox(p)
    job.refresh_from_db()
    assert (job.status, job.attempts) == ("pending", 1) and job.next_attempt_at > timezone.now()
    run_outbox(p, now=timezone.now() + timedelta(minutes=2))
    inv.refresh_from_db()
    assert inv.status == "stamped"


def test_a_rejection_can_be_fixed_and_sent_again(seller, buyer, users):
    inv = draft(seller, buyer)
    irn = "INV0001-94ND90NR-20261219"
    stamp(seller, users[0], inv, FakeProvider(reject={irn: {"message": "invalid HS code"}}))
    assert inv.status == "rejected" and not EInvoiceRecord.objects.exists()
    line = inv.lines.first()
    line.code = "998314"
    line.save()  # editable again, because NRS stamped nothing
    inv = stamp(seller, users[0], inv)
    assert inv.status == "stamped"


def test_a_stamped_invoice_and_its_lines_cannot_be_changed_or_deleted(seller, buyer, users):
    inv = stamp(seller, users[0], draft(seller, buyer))
    inv.note = "changed my mind"
    with pytest.raises(PermissionError):
        inv.save()
    inv.refresh_from_db()
    with pytest.raises(PermissionError):
        inv.delete()
    line = inv.lines.first()
    line.unit_price = D("1")
    with pytest.raises(PermissionError):
        line.save()
    with pytest.raises(Refused):
        recompute(inv)


def test_credit_notes_correct_a_stamped_invoice_and_cannot_exceed_it(seller, buyer, users):
    original = stamp(seller, users[0], draft(seller, buyer))  # payable 107,500
    cn = draft(seller, buyer, "CN0001", type_code="380", corrects=original, lines=[("Refund, part", "1", "40000", "standard")])
    mark_ready(seller, users[0], cn)  # 43,000
    too_much = draft(seller, buyer, "CN0002", type_code="380", corrects=original, lines=[("Refund, rest", "1", "61000", "standard")])
    with pytest.raises(Refused) as e:
        mark_ready(seller, users[0], too_much)  # 43,000 + 65,575 > 107,500
    assert e.value.code == "over_credit"


def test_a_credit_note_cannot_correct_an_unstamped_invoice(seller, buyer, users):
    original = draft(seller, buyer)
    cn = draft(seller, buyer, "CN0001", type_code="380", corrects=original)
    with pytest.raises(Refused) as e:
        mark_ready(seller, users[0], cn)
    assert e.value.code == "original_not_stamped"


def test_credit_note_payload_points_to_the_original_irn(seller, buyer, users):
    original = stamp(seller, users[0], draft(seller, buyer))
    cn = draft(seller, buyer, "CN0001", type_code="380", corrects=original, lines=[("Refund", "1", "1000", "standard")])
    mark_ready(seller, users[0], cn)
    payload = to_payload(cn, "CN0001-94ND90NR-20261219")
    assert payload["invoice_type_code"] == "380"
    assert payload["billing_reference"] == [{"irn": "INV0001-94ND90NR-20261219", "issue_date": "2026-12-19"}]
    assert payload["accounting_customer_party"]["tin"] == "23456789-0001"
    assert payload["legal_monetary_total"]["payable_amount"] == "1075.00"


# ── payments from the bank statement ──
def test_bank_credits_pay_invoices_and_queue_the_nrs_update(seller, buyer, users, accounts):
    inv = stamp(seller, users[0], draft(seller, buyer))  # 107,500
    c1 = mk(seller, accounts["gtb"], "bank_in", "2026-12-20", fiat_amount=D("50000"))
    c2 = mk(seller, accounts["gtb"], "bank_in", "2026-12-22", fiat_amount=D("80000"))
    link_payment(seller, users[0], inv, c1, "50000")
    inv.refresh_from_db()
    assert inv.payment_status == "partly_paid"
    with pytest.raises(Refused) as e:
        link_payment(seller, users[0], inv, c2, "80000")  # only 57,500 still owed
    assert e.value.code == "over_payment"
    link_payment(seller, users[0], inv, c2, "57500")
    inv.refresh_from_db()
    assert inv.payment_status == "paid"
    p = FakeProvider()
    run_outbox(p)
    assert [c[0] for c in p.calls] == ["update_payment", "update_payment"]


def test_a_bank_credit_cannot_be_applied_twice_over(seller, buyer, users, accounts):
    a = stamp(seller, users[0], draft(seller, buyer, "INV0001"))
    b = stamp(seller, users[0], draft(seller, buyer, "INV0002"))
    credit = mk(seller, accounts["gtb"], "bank_in", "2026-12-20", fiat_amount=D("150000"))
    link_payment(seller, users[0], a, credit, "107500")
    with pytest.raises(Refused) as e:
        link_payment(seller, users[0], b, credit, "107500")  # only 42,500 left on that credit
    assert e.value.code == "over_credit"


def test_only_bank_credits_can_pay_an_invoice(seller, buyer, users, accounts):
    inv = stamp(seller, users[0], draft(seller, buyer))
    out = mk(seller, accounts["gtb"], "bank_out", "2026-12-20", fiat_amount=D("-1000"))
    with pytest.raises(Refused):
        link_payment(seller, users[0], inv, out, "1000")


def test_credit_and_debit_notes_change_what_is_still_owed(seller, buyer, users, accounts):
    inv = stamp(seller, users[0], draft(seller, buyer))  # 107,500
    cn = stamp(seller, users[0], draft(seller, buyer, "CN0001", type_code="380", corrects=inv,
                                       lines=[("Refund", "1", "20000", "standard")]))  # 21,500 off
    assert cn.status == "stamped"
    credit = mk(seller, accounts["gtb"], "bank_in", "2026-12-20", fiat_amount=D("200000"))
    with pytest.raises(Refused) as e:
        link_payment(seller, users[0], inv, credit, "107500")  # only 86,000 owed after the credit note
    assert e.value.code == "over_payment"
    # a debit note that has not gone to NRS yet changes nothing
    dn = draft(seller, buyer, "DN0001", type_code="384", corrects=inv, lines=[("Extra hours", "1", "10000", "standard")])
    with pytest.raises(Refused):
        link_payment(seller, users[0], inv, credit, "96750")
    stamp(seller, users[0], dn)  # 10,750 more
    link_payment(seller, users[0], inv, credit, "96750")  # 107,500 - 21,500 + 10,750
    inv.refresh_from_db()
    assert inv.payment_status == "paid"
