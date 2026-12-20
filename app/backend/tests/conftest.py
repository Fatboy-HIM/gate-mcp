import time
from datetime import date
from decimal import Decimal as D

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from ledger.models import Account, Membership, NafemRate, Transaction, Workspace


@pytest.fixture(autouse=True)
def _no_gate(settings):
    """The setup gate (verified email, 2FA) has its own tests; every other test signs in directly."""
    settings.SECURITY_GATE = False
    settings.SMS_BACKEND = "memory"
    settings.REQUIRE_MFA_FOR_STAFF = False  # staff two-factor has its own test
    from django.core.cache import cache
    cache.clear()  # throttle counters must not leak from one test to the next


@pytest.fixture
def users(db):
    U = get_user_model()
    return U.objects.create_user("jessie", password="correct-horse-battery-1"), U.objects.create_user("adaeze", password="correct-horse-battery-2"), U.objects.create_user("stranger", password="correct-horse-battery-3")


@pytest.fixture
def ws(users):
    jessie, adaeze, _ = users
    w = Workspace.objects.create(name="Jessie I.")
    Membership.objects.create(workspace=w, user=jessie, role="owner")
    Membership.objects.create(workspace=w, user=adaeze, role="accountant")
    return w


@pytest.fixture
def accounts(ws):
    return {
        "opay": Account.objects.create(workspace=ws, name="Opay", kind="bank", opening_balance=D("470000.00"), opening_as_of=date(2026, 10, 29)),
        "gtb": Account.objects.create(workspace=ws, name="GTBank", kind="bank", opening_balance=D("433000.00"), opening_as_of=date(2026, 10, 29)),
        "bin": Account.objects.create(workspace=ws, name="Binance", kind="exchange"),
    }


@pytest.fixture
def rates(db):
    for on, r in [("2026-01-05", "1000"), ("2026-06-05", "1500"), ("2026-11-08", "1820"), ("2026-11-03", "1815"), ("2026-11-01", "1812")]:
        NafemRate.objects.create(on=date.fromisoformat(on), naira_per_usd=D(r), source="test table")


def mk(ws, account, kind, on, **kw):
    return Transaction.objects.create(workspace=ws, account=account, kind=kind, occurred_on=date.fromisoformat(on), **kw)


@pytest.fixture
def api():
    def client(user, fresh=True):
        c = APIClient()
        c.force_authenticate(user)
        if fresh:  # as if the password was confirmed a moment ago
            s = c.session
            s["fresh_at"] = int(time.time())
            s.save()
        return c
    return client
