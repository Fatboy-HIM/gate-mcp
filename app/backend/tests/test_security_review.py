"""Tests for the fixes from the security review of 28 Dec 2026 (docs/review/security-review-2026-12-28.md).

Each test names the weakness it closes, so a later change that reopens it fails here with a plain reason."""
import io
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pyotp
import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory

from ledger import security, yearend
from ledger.models import Account, Membership, SecurityEvent, Workspace

from .test_security import JSON, PW, enrol, login, post, signed_in

BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _clean(db):
    cache.clear()


# ── where a request comes from ──
def test_client_ip_ignores_forwarded_for_unless_proxies_are_declared(settings):
    req = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6")
    settings.TRUSTED_PROXY_COUNT = 0
    assert security.client_ip(req) == "10.0.0.1"  # a header the visitor wrote is not believed


def test_client_ip_reads_the_address_the_nearest_proxy_saw(settings):
    settings.TRUSTED_PROXY_COUNT = 1
    # the visitor forged the first entry; the proxy appended the real address last
    req = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6, 102.89.1.2")
    assert security.client_ip(req) == "102.89.1.2"


def test_security_log_records_the_real_address_behind_a_proxy(users, settings):
    settings.TRUSTED_PROXY_COUNT = 1
    Client(REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="102.89.1.2").post("/api/auth/login/", {"username": "jessie", "password": PW}, **JSON)
    assert SecurityEvent.objects.get(kind="login_ok").ip == "102.89.1.2"


# ── password spraying ──
def test_one_address_cannot_try_many_usernames(users):
    c = Client(REMOTE_ADDR="10.1.1.1")
    codes = [c.post("/api/auth/login/", {"username": "user%d" % i, "password": "guess"}, **JSON).status_code for i in range(31)]
    assert codes[:30] == [400] * 30 and codes[30] == 429
    # another address is not affected
    assert Client(REMOTE_ADDR="10.1.1.2").post("/api/auth/login/", {"username": "jessie", "password": PW}, **JSON).status_code == 200


# ── guessing six-digit codes over a whole day ──
def test_second_factor_pauses_after_twenty_wrong_codes_in_a_day(users):
    secret, _ = enrol(signed_in(users[0]))
    for _ in range(4):  # four sign-ins of five wrong codes each: the short window alone would allow this forever
        cache.delete("code:%s" % users[0].pk)
        c = Client()
        login(c)
        for _ in range(5):
            post(c, "auth/login/code/", {"code": "000000"})
    cache.delete("code:%s" % users[0].pk)
    c = Client()
    login(c)
    r = post(c, "auth/login/code/", {"code": pyotp.TOTP(secret).at(time.time() + 30)})
    assert r.status_code == 429 and r.json()["code"] == "account_locked"
    assert SecurityEvent.objects.filter(kind="login_code_locked").exists()


def test_the_daily_pause_also_covers_the_password_check_before_sensitive_actions(users):
    secret, _ = enrol(signed_in(users[0]))
    for _ in range(security.CODE_FAILS_PER_DAY):
        security.verify_second_factor(users[0], "000000")
    assert security.verify_second_factor(users[0], pyotp.TOTP(secret).at(time.time() + 30)) is None


# ── contact details used for account recovery and invitations ──
def test_replacing_a_verified_phone_needs_the_password_again(users):
    from ledger import sms
    from ledger.models import VerificationCode
    u = users[0]
    c = signed_in(u)
    post(c, "security/phone/", {"phone": "08031234567"})
    post(c, "security/phone/verify/", {"code": __import__("re").search(r"\d{6}", sms.OUTBOX[-1][1]).group(0)})
    VerificationCode.objects.filter(user=u).update(created_at="2000-01-01T00:00:00Z")
    r = post(c, "security/phone/", {"phone": "08039999999"})
    assert r.status_code == 403 and r.json()["code"] == "reauth"
    assert security.phone_verified(u)


# ── maker and checker on balance differences ──
def test_only_the_owner_records_why_a_balance_differs(ws, accounts, users, api):
    from datetime import date
    from decimal import Decimal
    from ledger.models import BalanceStatement
    BalanceStatement.objects.create(workspace=ws, account=accounts["opay"], as_of=date(2026, 11, 30), closing=Decimal("1.00"))
    r = api(users[1]).post("/api/workspaces/%d/balance-proof/explain/" % ws.pk, {"account": accounts["opay"].pk, "reason": "x"}, format="json")
    assert r.status_code == 403
    assert api(users[0]).post("/api/workspaces/%d/balance-proof/explain/" % ws.pk, {"account": accounts["opay"].pk, "reason": "Bank charge"}, format="json").status_code == 200


# ── one customer cannot learn about another's records ──
def test_another_workspaces_account_looks_the_same_as_no_account(ws, users, api):
    other = Workspace.objects.create(name="Someone else")
    Membership.objects.create(workspace=other, user=users[2], role="owner")
    theirs = Account.objects.create(workspace=other, name="Their bank", kind="bank")
    body = {"occurred_on": "2026-11-02", "kind": "bank_in", "fiat_amount": "100.00"}
    a = api(users[0]).post("/api/workspaces/%d/transactions/" % ws.pk, body | {"account": theirs.pk}, format="json")
    b = api(users[0]).post("/api/workspaces/%d/transactions/" % ws.pk, body | {"account": 999999}, format="json")
    assert a.status_code == b.status_code == 400
    assert a.json() == {"account": [b.json()["account"][0].replace("999999", str(theirs.pk))]}
    assert not other.transactions.exists()


# ── resource limits ──
def test_oversized_requests_are_refused_before_they_are_read(users):
    c = signed_in(users[0])
    r = c.generic("POST", "/api/workspaces/1/statement-import/", b"x", CONTENT_TYPE="application/octet-stream",
                  CONTENT_LENGTH=str(50 * 1024 * 1024))
    assert r.status_code == 413 and r.json()["code"] == "too_large"


def test_a_year_in_other_digits_is_refused_not_a_crash(ws, users, api):
    r = api(users[0]).get("/api/workspaces/%d/filing-checklist/?year=%s" % (ws.pk, "\u00b2\u00b2"))
    assert r.status_code == 400


def test_rate_file_zip_bomb_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", b"<x/>")
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (70 * 1024 * 1024))
    with pytest.raises(yearend.RateFileError, match="too large"):
        yearend.parse_cbn_rates(buf.getvalue(), "rates.xlsx")


def test_rate_file_with_too_many_rows_is_refused():
    data = ("Date,NFEM Rate\n" + "2026-01-01,1500\n" * (yearend.MAX_RATE_ROWS + 5)).encode()
    with pytest.raises(yearend.RateFileError, match="more than"):
        yearend.parse_cbn_rates(data, "rates.csv")


def test_signed_in_calls_have_a_rate_ceiling(settings):
    from django.conf import settings as s
    assert "rest_framework.throttling.UserRateThrottle" in s.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
    assert s.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["user"]


# ── production settings ──
def _prod_settings(**extra):
    env = dict(os.environ, CEELEDGER_ENV="production", CEELEDGER_SECRET_KEY="k" * 60, CEELEDGER_ALLOWED_HOSTS="ledger.example.com",
               CEELEDGER_FIELD_KEYS="2kPvDfa0J0Ug0V5L9i5ZpKkYxw9XoW0D1J8m7hQyF0E=", DJANGO_SETTINGS_MODULE="ceeledger.settings", **extra)
    code = "import django; django.setup(); from django.conf import settings as s; print(s.SESSION_COOKIE_NAME, s.TRUSTED_PROXY_COUNT, s.DEBUG)"
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True)


def test_production_session_cookie_uses_the_host_prefix():
    out = _prod_settings()
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["__Host-sessionid", "0", "False"]


def test_production_refuses_a_nonsense_proxy_count():
    assert _prod_settings(CEELEDGER_TRUSTED_PROXIES="many").returncode != 0
