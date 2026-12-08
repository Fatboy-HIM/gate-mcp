from datetime import date
from decimal import Decimal as D

import pytest
from django.db import IntegrityError, connection, transaction

from ledger import audit
from ledger.models import AuditEntry, Match, NafemRate, SignOff, Transaction
from .conftest import mk


def test_database_refuses_self_approval(ws, users):
    jessie, adaeze, _ = users
    with pytest.raises(IntegrityError), transaction.atomic():
        SignOff.objects.create(workspace=ws, prepared_by=adaeze, approved_by=adaeze, locked=True)


def test_database_refuses_locked_without_approver_and_approval_without_preparer(ws, users):
    jessie, adaeze, _ = users
    with pytest.raises(IntegrityError), transaction.atomic():
        SignOff.objects.create(workspace=ws, prepared_by=jessie, locked=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        SignOff.objects.create(workspace=ws, approved_by=adaeze)


def test_database_accepts_a_proper_signoff(ws, users):
    jessie, adaeze, _ = users
    SignOff.objects.create(workspace=ws, prepared_by=jessie, approved_by=adaeze, locked=True)


def test_each_sale_and_credit_links_once(ws, accounts, users):
    jessie = users[0]
    s1 = mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="USDT", units=D("300"), fiat_amount=D("546000"))
    s2 = mk(ws, accounts["bin"], "p2p_sale", "2026-11-08", asset="USDT", units=D("300"), fiat_amount=D("546000"))
    c = mk(ws, accounts["gtb"], "bank_in", "2026-11-08", fiat_amount=D("546000"))
    Match.objects.create(workspace=ws, sale=s1, credit=c, by=jessie)
    with pytest.raises(IntegrityError), transaction.atomic():
        Match.objects.create(workspace=ws, sale=s2, credit=c, by=jessie)  # credit already used
    with pytest.raises(IntegrityError), transaction.atomic():
        Match.objects.create(workspace=ws, sale=s1, credit=mk(ws, accounts["gtb"], "bank_in", "2026-11-09", fiat_amount=D("1")), by=jessie)


@pytest.mark.parametrize("kw", [
    dict(kind="buy", units=D("0"), fiat_amount=D("10")),                         # zero units
    dict(kind="sale", units=D("1"), fiat_amount=D("0")),                          # a sale must bring in naira
    dict(kind="swap", units=D("1"), usd_amount=D("10")),                          # a swap needs its other leg
    dict(kind="bank_in"),                                                          # a bank row needs an amount
    dict(kind="buy", units=D("1"), fiat_amount=D("10"), category=7),              # category 1 to 6
    dict(kind="buy", units=D("1"), fiat_amount=D("10"), fee_usd=D("-1")),         # no negative fee
])
def test_transaction_constraints(ws, accounts, kw):
    with pytest.raises(IntegrityError), transaction.atomic():
        mk(ws, accounts["bin"], on="2026-11-08", asset="BTC", **kw)


def test_import_is_idempotent_per_source(ws, accounts):
    kw = dict(source="binance", source_ref="ord-1", units=D("1"), fiat_amount=D("10"), asset="BTC")
    mk(ws, accounts["bin"], "buy", "2026-11-08", **kw)
    with pytest.raises(IntegrityError), transaction.atomic():
        mk(ws, accounts["bin"], "buy", "2026-11-09", **kw)
    mk(ws, accounts["bin"], "buy", "2026-11-09", source="binance", source_ref="", units=D("1"), fiat_amount=D("10"), asset="BTC")  # blank refs may repeat
    mk(ws, accounts["bin"], "buy", "2026-11-09", source="binance", source_ref="", units=D("1"), fiat_amount=D("10"), asset="BTC")


def test_rates_must_be_positive(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        NafemRate.objects.create(on=date(2026, 1, 1), naira_per_usd=D("0"), source="x")


def test_audit_chain_is_intact_then_detects_a_direct_edit(ws, users):
    jessie = users[0]
    for i in range(4):
        audit.append(ws, jessie, "step %d" % i, {"n": i, "amount": D("10.50")})
    assert audit.verify(ws) == {"intact": True, "entries": 4, "first_bad_seq": None}
    with connection.cursor() as cur:  # an attacker with database access edits an old row
        cur.execute("UPDATE ledger_auditentry SET action = %s WHERE workspace_id = %s AND seq = 2", ["step 1 (edited)", ws.pk])
    assert audit.verify(ws) == {"intact": False, "entries": 4, "first_bad_seq": 2}


def test_audit_detects_a_deleted_middle_entry(ws, users):
    for i in range(3):
        audit.append(ws, users[0], "s%d" % i)
    with connection.cursor() as cur:
        cur.execute("DELETE FROM ledger_auditentry WHERE workspace_id = %s AND seq = 2", [ws.pk])
    assert audit.verify(ws)["intact"] is False


def test_audit_is_append_only_through_the_orm(ws, users):
    e = audit.append(ws, users[0], "first")
    e.action = "changed"
    with pytest.raises(PermissionError):
        e.save()
    with pytest.raises(PermissionError):
        e.delete()
    with pytest.raises(PermissionError):
        AuditEntry.objects.filter(workspace=ws).update(action="x")
    with pytest.raises(PermissionError):
        AuditEntry.objects.filter(workspace=ws).delete()
