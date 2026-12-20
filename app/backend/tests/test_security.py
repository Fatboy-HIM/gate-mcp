import re
import time

import pyotp
import pytest
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import Client

from ledger import security, sms
from ledger.models import Profile, SecurityEvent, VerificationCode, Workspace

PW = "correct-horse-battery-1"
JSON = {"content_type": "application/json"}


@pytest.fixture(autouse=True)
def _clean(db):
    cache.clear()
    sms.OUTBOX.clear()
    mail.outbox.clear()


def signed_in(user):
    c = Client()
    c.force_login(user)
    return c


def post(c, path, body=None):
    return c.post("/api/" + path, body or {}, **JSON)


def last_code():
    """The six-digit code in the most recent email."""
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)


def sms_code():
    return re.search(r"\b(\d{6})\b", sms.OUTBOX[-1][1]).group(1)


def void_cooldown(user, channel):
    VerificationCode.objects.filter(user=user, channel=channel).update(created_at="2000-01-01T00:00:00Z")


# ── email codes ──
def test_email_code_verifies_the_address(users):
    u = users[0]
    c = signed_in(u)
    r = post(c, "security/email/", {"email": "Jessie@Example.com"})
    assert r.status_code == 200 and r.json()["sent_to"].endswith("@example.com") and "essie" not in r.json()["sent_to"]
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["jessie@example.com"]
    assert not security.email_verified(u)
    assert post(c, "security/email/verify/", {"code": "000000"}).status_code == 400
    assert post(c, "security/email/verify/", {"code": last_code()}).status_code == 200
    u.refresh_from_db()
    assert security.email_verified(u)


def test_changing_the_email_clears_verification(users):
    u = users[0]
    c = signed_in(u)
    post(c, "security/email/", {"email": "a@example.com"})
    post(c, "security/email/verify/", {"code": last_code()})
    void_cooldown(u, "email")
    post(c, "security/email/", {"email": "b@example.com"})
    u.refresh_from_db()
    assert not security.email_verified(u)


def test_a_code_for_the_old_address_does_not_verify_the_new_one(users):
    u = users[0]
    c = signed_in(u)
    post(c, "security/email/", {"email": "a@example.com"})
    old = last_code()
    void_cooldown(u, "email")
    post(c, "security/email/", {"email": "b@example.com"})
    assert post(c, "security/email/verify/", {"code": old}).status_code == 400


def test_codes_expire_lock_after_five_wrong_tries_and_cannot_be_asked_for_too_often(users):
    u = users[0]
    c = signed_in(u)
    post(c, "security/email/", {"email": "a@example.com"})
    code = last_code()
    assert post(c, "security/email/", {"email": "a@example.com"}).status_code == 429  # within a minute
    for _ in range(5):
        assert post(c, "security/email/verify/", {"code": "999999" if code != "999999" else "111111"}).status_code == 400
    r = post(c, "security/email/verify/", {"code": code})  # right code, but the sixth try
    assert r.status_code == 429 and r.json()["code"] in ("too_many_tries", "account_locked")
    VerificationCode.objects.all().update(created_at="2000-01-01T00:00:00Z")
    post(c, "security/email/", {"email": "a@example.com"})
    VerificationCode.objects.filter(used_at__isnull=True).update(expires_at="2000-01-01T00:00:00Z")
    assert post(c, "security/email/verify/", {"code": last_code()}).json()["code"] == "expired"


def test_only_the_hash_of_a_code_is_stored(users):
    post(signed_in(users[0]), "security/email/", {"email": "a@example.com"})
    code = last_code()
    row = VerificationCode.objects.get()
    assert code not in row.code_hash and len(row.code_hash) == 64


def test_malformed_email_is_refused(users):
    assert post(signed_in(users[0]), "security/email/", {"email": "not an email"}).status_code == 400


# ── phone codes ──
@pytest.mark.parametrize("typed,stored", [("08012345678", "+2348012345678"), ("234 801 234 5678", "+2348012345678"),
                                          ("+44 7700 900123", "+447700900123"), ("0701-234-5678", "+2347012345678")])
def test_phone_numbers_are_normalised(typed, stored):
    assert security.normalise_phone(typed) == stored


@pytest.mark.parametrize("bad", ["", "12345", "0123456789", "+0123456789", "phone", "+234"])
def test_bad_phone_numbers_are_refused(bad):
    from ledger.services import Refused
    with pytest.raises(Refused):
        security.normalise_phone(bad)


def test_phone_flow_and_encryption_at_rest(users):
    u = users[0]
    c = signed_in(u)
    r = post(c, "security/phone/", {"phone": "08012345678"})
    assert r.status_code == 200 and "801234" not in r.json()["sent_to"]
    assert sms.OUTBOX[-1][0] == "+2348012345678"
    assert post(c, "security/phone/verify/", {"code": sms_code()}).status_code == 200
    assert security.phone_verified(u)
    with connection.cursor() as cur:
        cur.execute("SELECT phone FROM ledger_profile WHERE user_id = %s", [u.pk])
        raw = cur.fetchone()[0]
    assert raw.startswith("enc1:") and "2348012345678" not in raw
    assert Profile.objects.get(user=u).phone == "+2348012345678"


def test_phone_verification_says_so_when_texts_are_not_set_up(users, settings):
    settings.SMS_BACKEND = "disabled"
    r = post(signed_in(users[0]), "security/phone/", {"phone": "08012345678"})
    assert r.status_code == 503 and "not set up" in r.json()["error"]
    assert not VerificationCode.objects.filter(used_at__isnull=True).exists()


# ── authenticator app ──
def reauth(c, password=PW, code=None):
    body = {"password": password}
    if code:
        body["code"] = code
    return post(c, "auth/reauth/", body)


def enrol(c):
    assert reauth(c).status_code == 200
    s = post(c, "security/mfa/start/").json()
    r = post(c, "security/mfa/confirm/", {"code": pyotp.TOTP(s["secret"]).now()})
    assert r.status_code == 200
    return s["secret"], r.json()["recovery_codes"]


def test_starting_two_factor_needs_a_fresh_password_check(users):
    c = signed_in(users[0])
    r = post(c, "security/mfa/start/")
    assert r.status_code == 403 and r.json()["code"] == "reauth"
    assert reauth(c, "wrong").status_code == 400
    assert reauth(c).status_code == 200
    s = post(c, "security/mfa/start/").json()
    assert s["uri"].startswith("otpauth://totp/") and "Cee%20Ledger" in s["uri"] and s["qr_svg"].lstrip().startswith("<svg")


def test_enrolment_needs_a_correct_code_and_returns_ten_recovery_codes(users):
    c = signed_in(users[0])
    reauth(c)
    s = post(c, "security/mfa/start/").json()
    assert post(c, "security/mfa/confirm/", {"code": "123456"}).status_code in (400,)
    codes = post(c, "security/mfa/confirm/", {"code": pyotp.TOTP(s["secret"]).now()}).json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10 and all(re.fullmatch(r"[a-z2-9]{4}-[a-z2-9]{4}-[a-z2-9]{4}", x) for x in codes)
    p = Profile.objects.get(user=users[0])
    assert p.mfa_enabled_at and p.mfa_pending == "" and len(p.recovery_hashes) == 10
    assert not any(x.replace("-", "") in str(p.recovery_hashes) for x in codes)
    with connection.cursor() as cur:
        cur.execute("SELECT mfa_secret FROM ledger_profile WHERE user_id = %s", [users[0].pk])
        assert cur.fetchone()[0].startswith("enc1:")


def test_an_authenticator_code_works_once(users, monkeypatch):
    c = signed_in(users[0])
    secret, _ = enrol(c)
    p = Profile.objects.get(user=users[0])
    code = pyotp.TOTP(secret).now()
    assert security.verify_second_factor(users[0], code) is None  # that step was used to enrol
    later = pyotp.TOTP(secret).at(time.time() + 30)
    assert security.verify_second_factor(users[0], later) == "totp"
    assert security.verify_second_factor(users[0], later) is None  # replay
    assert p.mfa_last_step < Profile.objects.get(user=users[0]).mfa_last_step


def test_codes_from_far_away_steps_are_rejected(users):
    secret, _ = enrol(signed_in(users[0]))
    assert security.verify_second_factor(users[0], pyotp.TOTP(secret).at(time.time() + 300)) is None
    assert security.verify_second_factor(users[0], "12345") is None and security.verify_second_factor(users[0], "abcdef") is None


def test_recovery_code_burns_on_use_and_renewal_voids_the_old_set(users):
    secret, codes = enrol(signed_in(users[0]))
    assert security.verify_second_factor(users[0], codes[0].upper()) == "recovery"
    assert security.verify_second_factor(users[0], codes[0]) is None
    assert len(Profile.objects.get(user=users[0]).recovery_hashes) == 9
    c = signed_in(users[0])
    reauth(c, code=pyotp.TOTP(secret).at(time.time() + 30))
    new = post(c, "security/mfa/recovery/").json()["recovery_codes"]
    assert len(new) == 10
    assert security.verify_second_factor(users[0], codes[1]) is None
    assert security.verify_second_factor(users[0], new[0]) == "recovery"


def test_owner_can_turn_two_factor_off_but_an_accountant_cannot(users, ws):
    jessie, adaeze, _ = users
    c = signed_in(jessie)
    enrol(c)
    assert post(c, "security/mfa/disable/").status_code == 200
    assert not Profile.objects.get(user=jessie).mfa_enabled_at
    c2 = signed_in(adaeze)
    reauth(c2, "correct-horse-battery-2")
    s = post(c2, "security/mfa/start/").json()
    post(c2, "security/mfa/confirm/", {"code": pyotp.TOTP(s["secret"]).now()})
    r = post(c2, "security/mfa/disable/")
    assert r.status_code == 409 and r.json()["code"] == "required"


# ── sign-in ──
def login(c, user="jessie", password=PW):
    return post(c, "auth/login/", {"username": user, "password": password})


def test_sign_in_without_two_factor_is_one_step(users):
    c = Client()
    r = login(c)
    assert r.status_code == 200 and r.json() == {"step": "done", "username": "jessie"}
    assert c.get("/api/auth/me/").status_code == 200


def test_sign_in_with_two_factor_stops_at_the_code_step(users):
    secret, codes = enrol(signed_in(users[0]))
    c = Client()
    r = login(c)
    assert r.json() == {"step": "code"}
    assert c.get("/api/auth/me/").status_code in (401, 403)  # not signed in yet
    assert post(c, "auth/login/code/", {"code": "000000"}).status_code == 400
    assert c.get("/api/auth/me/").status_code in (401, 403)
    ok = post(c, "auth/login/code/", {"code": pyotp.TOTP(secret).at(time.time() + 30)})
    assert ok.status_code == 200 and ok.json()["step"] == "done"
    assert c.get("/api/auth/me/").status_code == 200


def test_recovery_code_signs_in_and_is_logged(users):
    _, codes = enrol(signed_in(users[0]))
    c = Client()
    login(c)
    assert post(c, "auth/login/code/", {"code": codes[3]}).status_code == 200
    assert SecurityEvent.objects.filter(kind="recovery_code_used").exists()


def test_code_step_without_a_password_step_is_refused(users):
    enrol(signed_in(users[0]))
    r = post(Client(), "auth/login/code/", {"code": "123456"})
    assert r.status_code == 400 and r.json()["code"] == "timeout"


def test_pending_sign_in_expires(users):
    secret, _ = enrol(signed_in(users[0]))
    c = Client()
    login(c)
    s = c.session
    s["pending_at"] = int(time.time()) - 400
    s.save()
    assert post(c, "auth/login/code/", {"code": pyotp.TOTP(secret).at(time.time() + 30)}).json()["code"] == "timeout"


def test_five_wrong_codes_end_the_pending_sign_in(users):
    secret, _ = enrol(signed_in(users[0]))
    c = Client()
    login(c)
    codes = [post(c, "auth/login/code/", {"code": "000000"}).status_code for _ in range(6)]
    assert codes[-1] == 429
    assert post(c, "auth/login/code/", {"code": pyotp.TOTP(secret).at(time.time() + 30)}).status_code == 400


def test_account_locks_after_ten_wrong_passwords_even_from_other_addresses(users):
    for i in range(10):
        Client(REMOTE_ADDR="10.0.0.%d" % i).post("/api/auth/login/", {"username": "jessie", "password": "nope-%d" % i}, **JSON)
    r = Client(REMOTE_ADDR="10.9.9.9").post("/api/auth/login/", {"username": "jessie", "password": PW}, **JSON)
    assert r.status_code == 429 and r.json()["code"] in ("too_many_tries", "account_locked")


def test_unknown_user_and_wrong_password_look_the_same(users):
    a = post(Client(), "auth/login/", {"username": "nobody", "password": "x"})
    b = post(Client(), "auth/login/", {"username": "jessie", "password": "x"})
    assert (a.status_code, a.json()) == (b.status_code, b.json())


def test_failed_and_successful_sign_ins_are_recorded(users):
    c = Client()
    login(c, password="wrong")
    login(c)
    kinds = list(SecurityEvent.objects.order_by("id").values_list("kind", flat=True))
    assert kinds == ["login_failed", "login_ok"]


# ── gate ──
def test_gate_blocks_the_api_until_the_email_is_verified(users, settings):
    settings.SECURITY_GATE = True
    c = signed_in(users[0])
    r = c.get("/api/workspaces/")
    assert r.status_code == 403 and r.json()["code"] == "security_setup" and r.json()["missing"] == ["email"]
    assert c.get("/api/security/").status_code == 200 and c.get("/api/auth/me/").status_code == 200
    assert c.get("/api/privacy/requests/").status_code == 200
    post(c, "security/email/", {"email": "jessie@example.com"})
    post(c, "security/email/verify/", {"code": last_code()})
    assert c.get("/api/workspaces/").status_code == 200


def test_accountants_need_email_authenticator_and_phone(users, ws, settings):
    settings.SECURITY_GATE = True
    c = signed_in(users[1])
    assert c.get("/api/workspaces/").json()["missing"] == ["email", "mfa", "phone"]
    post(c, "security/email/", {"email": "adaeze@example.com"})
    post(c, "security/email/verify/", {"code": last_code()})
    reauth(c, "correct-horse-battery-2")
    s = post(c, "security/mfa/start/").json()
    post(c, "security/mfa/confirm/", {"code": pyotp.TOTP(s["secret"]).now()})
    assert c.get("/api/workspaces/").json()["missing"] == ["phone"]
    post(c, "security/phone/", {"phone": "08099998888"})
    post(c, "security/phone/verify/", {"code": sms_code()})
    assert c.get("/api/workspaces/").status_code == 200


def test_gate_can_waive_phone_only_by_explicit_setting(users, ws, settings):
    settings.SECURITY_GATE, settings.REQUIRE_PHONE_FOR_ACCOUNTANTS = True, False
    assert security.required(users[1])["phone"] is False and security.required(users[1])["mfa"] is True


def test_revoked_accountant_is_no_longer_held_to_accountant_rules(users, ws):
    from ledger.models import Membership
    Membership.objects.filter(user=users[1]).update(revoked=True)
    assert security.required(users[1]) == {"email": True, "phone": False, "mfa": False}


# ── sensitive actions, sessions, passwords ──
def test_approval_needs_a_fresh_password_check(ws, users, api):
    c = api(users[1], fresh=False)
    r = c.post("/api/workspaces/%d/signoff/approve/" % ws.pk)
    assert r.status_code == 403 and r.json()["code"] == "reauth"


def test_fresh_check_expires(users, api):
    c = api(users[0])
    s = c.session
    s["fresh_at"] = int(time.time()) - 601
    s.save()
    assert c.post("/api/security/mfa/start/").json()["code"] == "reauth"


def test_password_change_rules_and_other_sessions_end(users):
    other = signed_in(users[0])
    c = Client()
    login(c)
    assert post(c, "auth/password/", {"old_password": "wrong", "new_password": "a-brand-new-passphrase-9"}).status_code == 400
    assert "at least 15" in post(c, "auth/password/", {"old_password": PW, "new_password": "short"}).json()["error"]
    assert post(c, "auth/password/", {"old_password": PW, "new_password": PW}).status_code == 400
    assert post(c, "auth/password/", {"old_password": PW, "new_password": "a-brand-new-passphrase-9"}).status_code == 200
    assert c.get("/api/auth/me/").status_code == 200       # this session carries on
    assert other.get("/api/auth/me/").status_code in (401, 403)  # every other one is signed out
    assert login(Client(), password="a-brand-new-passphrase-9").status_code == 200


def test_passwords_are_stored_with_argon2(users):
    assert users[0].password.startswith("argon2$")


def test_idle_sessions_end(users, settings):
    c = signed_in(users[0])
    assert c.get("/api/auth/me/").status_code == 200
    s = c.session
    s["last_seen"] = int(time.time()) - settings.SESSION_IDLE_SECONDS - 5
    s.save()
    r = c.get("/api/auth/me/")
    assert r.status_code == 401 and r.json()["code"] == "idle"
    assert c.get("/api/auth/me/").status_code in (401, 403)


def test_api_answers_are_not_cacheable_and_carry_a_locked_down_policy(users):
    r = signed_in(users[0]).get("/api/auth/me/")
    assert r["Cache-Control"] == "no-store" and "default-src 'none'" in r["Content-Security-Policy"]
    assert "camera=()" in r["Permissions-Policy"] and r["Referrer-Policy"] == "no-referrer"


# ── encryption at rest ──
def test_tax_id_is_encrypted_in_the_database(db):
    w = Workspace.objects.create(name="Acme", tax_id="1234567890-0001")
    with connection.cursor() as cur:
        cur.execute("SELECT tax_id FROM ledger_workspace WHERE id = %s", [w.pk])
        raw = cur.fetchone()[0]
    assert raw.startswith("enc1:") and "1234567890" not in raw
    assert Workspace.objects.get(pk=w.pk).tax_id == "1234567890-0001"


def test_plain_text_values_from_before_encryption_still_read(db):
    w = Workspace.objects.create(name="Old")
    with connection.cursor() as cur:
        cur.execute("UPDATE ledger_workspace SET tax_id = %s WHERE id = %s", ["PLAIN-1", w.pk])
    assert Workspace.objects.get(pk=w.pk).tax_id == "PLAIN-1"


def test_a_missing_key_is_a_loud_error_not_silent_garbage(db, settings):
    from cryptography.fernet import Fernet
    from django.core.exceptions import ImproperlyConfigured
    w = Workspace.objects.create(name="Keyed", tax_id="SECRET-ID")
    settings.FIELD_ENCRYPTION_KEYS = [Fernet.generate_key().decode()]
    with pytest.raises(ImproperlyConfigured, match="CEELEDGER_FIELD_KEYS"):
        Workspace.objects.get(pk=w.pk)


def test_old_key_still_reads_after_rotation(db, settings):
    from cryptography.fernet import Fernet
    w = Workspace.objects.create(name="Rotate", tax_id="ROTATE-ME")
    settings.FIELD_ENCRYPTION_KEYS = [Fernet.generate_key().decode()] + list(settings.FIELD_ENCRYPTION_KEYS)
    assert Workspace.objects.get(pk=w.pk).tax_id == "ROTATE-ME"
    Workspace.objects.get(pk=w.pk).save()  # written again, now with the new first key
    with connection.cursor() as cur:
        cur.execute("SELECT tax_id FROM ledger_workspace WHERE id = %s", [w.pk])
        raw = cur.fetchone()[0]
    assert Fernet(settings.FIELD_ENCRYPTION_KEYS[0]).decrypt(raw[len("enc1:"):].encode()) == b"ROTATE-ME"  # the new key alone opens it


# ── housekeeping ──
def test_prune_removes_only_old_history_and_old_codes(users):
    from datetime import timedelta
    from django.core.management import call_command
    from django.utils import timezone
    old = SecurityEvent.objects.create(user=users[0], username="jessie", kind="login_ok")
    new = SecurityEvent.objects.create(user=users[0], username="jessie", kind="login_ok")
    SecurityEvent.objects.filter(pk=old.pk).update(at=timezone.now() - timedelta(days=400))
    post(signed_in(users[0]), "security/email/", {"email": "a@example.com"})
    VerificationCode.objects.update(created_at=timezone.now() - timedelta(days=2))
    call_command("prune_security_events")
    kept = set(SecurityEvent.objects.values_list("pk", flat=True))
    assert old.pk not in kept and new.pk in kept and VerificationCode.objects.count() == 0


def test_deployment_checks_flag_the_unsafe_combinations(settings):
    from ledger.checks import deployment_security
    settings.EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
    settings.SECURITY_GATE, settings.REQUIRE_PHONE_FOR_ACCOUNTANTS, settings.SMS_BACKEND = True, True, "disabled"
    ids = {m.id for m in deployment_security(None)}
    assert {"ledger.E001", "ledger.W002", "ledger.W003"} <= ids
    settings.SECURITY_GATE = False
    assert "ledger.W001" in {m.id for m in deployment_security(None)}


def test_confirming_with_two_factor_on_asks_for_the_code_in_plain_words(users):
    enrol(signed_in(users[0]))
    c = signed_in(users[0])
    r = reauth(c)
    assert r.status_code == 400 and r.json()["code"] == "code_needed" and "six-digit code" in r.json()["error"]


# ── regressions from the independent review ──
def test_a_value_that_starts_with_the_encryption_prefix_is_still_encrypted_and_readable(ws, users, api):
    r = api(users[0]).patch("/api/workspaces/%d/" % ws.pk, {"tax_id": "enc1:not-a-token"}, format="json")
    assert r.status_code == 200
    with connection.cursor() as cur:
        cur.execute("select tax_id from ledger_workspace where id=%s", [ws.pk])
        stored = cur.fetchone()[0]
    assert stored.startswith("enc1:") and stored != "enc1:not-a-token"
    assert api(users[1]).get("/api/workspaces/").status_code == 200 and Workspace.objects.get(pk=ws.pk).tax_id == "enc1:not-a-token"


def test_changing_the_password_does_not_stand_in_for_the_second_step(users, api):
    c = api(users[0])
    secret, _ = enrol(c)
    s = c.session
    s["fresh_at"] = int(time.time()) - 601
    s.save()
    assert post(c, "auth/password/", {"old_password": PW, "new_password": "a-brand-new-passphrase-9"}).status_code == 200
    r = post(c, "security/mfa/disable/")
    assert r.status_code == 403 and r.json()["code"] == "reauth"


def test_a_session_ends_after_a_working_day_however_often_it_is_used(users, settings):
    c = signed_in(users[0])
    s = c.session
    s["login_at"] = int(time.time()) - settings.SESSION_COOKIE_AGE - 5
    s["last_seen"] = int(time.time())
    s.save()
    r = c.get("/api/auth/me/")
    assert r.status_code == 401 and r.json()["code"] == "idle"


def test_a_failed_sign_in_never_keeps_what_was_typed_unless_it_names_a_real_account(db, users):
    c = Client()
    post(c, "auth/login/", {"username": "MyS3cretPassw0rd!", "password": "x"})
    post(c, "auth/login/", {"username": "JESSIE", "password": "wrong"})
    names = set(SecurityEvent.objects.filter(kind="login_failed").values_list("username", flat=True))
    assert names == {"(no such account)", "jessie"}


def test_phone_is_not_demanded_where_no_text_can_be_sent(users, ws, settings):
    settings.REQUIRE_PHONE_FOR_ACCOUNTANTS, settings.SMS_BACKEND = True, "disabled"
    assert security.required(users[1])["phone"] is False
    settings.SMS_BACKEND = "memory"
    assert security.required(users[1])["phone"] is True


def test_settings_that_must_be_true_or_false_or_a_number_say_so_instead_of_guessing(ws, users, api):
    c = api(users[0])
    u = "/api/workspaces/%d/" % ws.pk
    assert c.patch(u, {"deduct_fees": "false"}, format="json").status_code == 400
    assert c.patch(u, {"carry_back_days": "abc"}, format="json").status_code == 400
    assert c.patch(u, {"first_dollar_year": [2026]}, format="json").status_code == 400
    assert c.patch(u, {"deduct_fees": True, "carry_back_days": 3}, format="json").status_code == 200


def test_spreadsheet_formulas_are_defused_even_after_leading_whitespace():
    from ledger.views_more import _cell
    assert _cell("=1+1").startswith("'") and _cell("\t=1+1").startswith("'") and _cell(" @SUM(A1)").startswith("'")
    assert _cell("-1500.50") == "-1500.50" and _cell("Rent") == "Rent"


def test_attestations_cannot_be_changed_after_the_pack_is_locked(ws, accounts, users, api):
    from django.utils import timezone
    from ledger.models import SignOff
    now = timezone.now()
    SignOff.objects.update_or_create(workspace=ws, defaults={"prepared_by": users[0], "prepared_at": now, "approved_by": users[1], "approved_at": now, "locked": True})
    r = api(users[1]).post("/api/workspaces/%d/balance-proof/attest/" % ws.pk, {"accounts": [accounts["gtb"].pk]}, format="json")
    assert r.status_code == 409


# ── Hardening from the Cloudflare / OWASP / NIST review (docs/research/phase6/security-standards.md) ──
from django.test import RequestFactory, override_settings

from ledger.netutil import client_ip


def _req(xff=None, peer="10.0.0.1"):
    extra = {"REMOTE_ADDR": peer}
    if xff is not None:
        extra["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/api/health/", **extra)


def test_client_ip_ignores_forwarded_header_unless_behind_a_proxy():
    with override_settings(BEHIND_PROXY=False):
        assert client_ip(_req("203.0.113.9")) == "10.0.0.1"


def test_client_ip_counts_from_the_right_so_a_caller_cannot_forge_it():
    with override_settings(BEHIND_PROXY=True, PROXY_HOPS=1):
        assert client_ip(_req("6.6.6.6, 203.0.113.9")) == "203.0.113.9"  # the caller wrote 6.6.6.6; the proxy added the rest
    with override_settings(BEHIND_PROXY=True, PROXY_HOPS=2):
        assert client_ip(_req("6.6.6.6, 203.0.113.9, 198.51.100.4")) == "203.0.113.9"
        assert client_ip(_req("203.0.113.9")) == "10.0.0.1"  # fewer addresses than proxies: not trusted
        assert client_ip(_req("not-an-ip, also-bad")) == "10.0.0.1"


@pytest.mark.django_db
def test_every_answer_carries_the_security_headers(client):
    r = client.get("/api/health/")
    assert r["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert r["Cache-Control"] == "no-store"
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["Referrer-Policy"] == "no-referrer"
    assert r["Cross-Origin-Opener-Policy"] == "same-origin"
    assert r["Cross-Origin-Resource-Policy"] == "same-origin"
    assert "camera=()" in r["Permissions-Policy"]
    page = client.get("/nothing-here/")  # a page outside /api/ gets the stricter-for-pages policy, not the API one
    assert "script-src 'self'" in page["Content-Security-Policy"] and "frame-ancestors 'none'" in page["Content-Security-Policy"]
    assert "unsafe-eval" not in page["Content-Security-Policy"]


def test_session_cookie_is_strict_and_http_only():
    from django.conf import settings
    assert settings.SESSION_COOKIE_SAMESITE == "Strict" and settings.SESSION_COOKIE_HTTPONLY


def test_passwords_must_be_fifteen_characters_and_not_common():
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):
        validate_password("Abcdef1!ghij")          # 12 characters: passed before, too short now
    with pytest.raises(ValidationError):
        validate_password("yfdbufnjh10305070")           # 17 characters, but on the common-password list
    validate_password("correct horse battery staple")  # length, no composition rules (NIST 800-63B-4)


def test_sign_out_other_sessions_keeps_this_one_and_needs_a_fresh_password_check(users):
    other = signed_in(users[0])
    c = Client()
    login(c)
    s = c.session
    s["fresh_at"] = int(time.time()) - 601
    s.save()
    assert post(c, "auth/sessions/end-others/").json()["code"] == "reauth"
    assert other.get("/api/auth/me/").status_code == 200  # nothing ended without the check
    assert post(c, "auth/reauth/", {"password": PW}).status_code == 200
    assert post(c, "auth/sessions/end-others/").json() == {"ended": 1}
    assert other.get("/api/auth/me/").status_code in (401, 403)
    assert c.get("/api/auth/me/").status_code == 200


# ── Second hardening round: breached passwords, session list, staff session end, new-device email ──
def test_breached_password_check_uses_only_a_hash_prefix_and_fails_open():
    import hashlib
    from ledger.validators import pwned_count
    h = hashlib.sha1(b"hunter2hunter2hunter2").hexdigest().upper()
    seen = []
    def fake(prefix):
        seen.append(prefix)
        return "0000000000000000000000000000000000A:3\r\n%s:42\r\n" % h[5:]
    assert pwned_count("hunter2hunter2hunter2", fake) == 42
    assert seen == [h[:5]] and len(seen[0]) == 5          # nothing but five hex characters left the server
    assert pwned_count("a-different-long-passphrase", lambda p: "ABC:1\r\n") == 0

    def down(prefix):
        raise OSError("no network")
    assert pwned_count("anything at all really", down) == 0  # the service being down never blocks a password change


def test_breached_validator_rejects(monkeypatch):
    from django.core.exceptions import ValidationError
    from ledger import validators
    monkeypatch.setattr(validators, "pwned_count", lambda pw, fetch=None: 7)
    with pytest.raises(ValidationError):
        validators.BreachedPasswordValidator().validate("whatever-long-enough-1")


def test_session_list_and_end_one(users):
    other = signed_in(users[0])
    c = Client()
    login(c)
    rows = c.get("/api/auth/sessions/").json()
    assert len(rows) == 2 and sum(r["current"] for r in rows) == 1
    assert all("session_key" not in r and len(r["id"]) == 16 for r in rows)  # a handle, never the credential
    target = next(r for r in rows if not r["current"])
    mine = next(r for r in rows if r["current"])
    assert post(c, "auth/sessions/%s/end/" % mine["id"]).status_code == 400   # use sign out for this device
    assert post(c, "auth/sessions/%s/end/" % target["id"]).json() == {"ended": 1}
    assert post(c, "auth/sessions/%s/end/" % target["id"]).status_code == 400  # already over
    assert other.get("/api/auth/me/").status_code in (401, 403)


def test_staff_can_end_a_users_sessions_but_others_cannot(users):
    victim = signed_in(users[1])
    c = Client()
    login(c)
    assert post(c, "staff/users/%d/end-sessions/" % users[1].pk).status_code == 403  # not staff
    users[0].is_staff = True
    users[0].save()
    r = post(c, "staff/users/%d/end-sessions/" % users[1].pk)
    assert r.status_code == 200 and r.json() == {"ended": 1}
    assert victim.get("/api/auth/me/").status_code in (401, 403)


def test_new_device_sign_in_sends_an_email_but_the_first_and_a_known_one_do_not(users, settings):
    users[0].email = "jessie@example.com"
    users[0].save()
    mail.outbox.clear()
    c = Client(HTTP_USER_AGENT="Browser-A")
    login(c)
    assert not [m for m in mail.outbox if "New sign-in" in m.subject]        # first sign-in ever
    Client(HTTP_USER_AGENT="Browser-A").post("/api/auth/login/", {"username": "jessie", "password": PW}, **JSON)
    assert not [m for m in mail.outbox if "New sign-in" in m.subject]        # same browser again
    Client(HTTP_USER_AGENT="Browser-B").post("/api/auth/login/", {"username": "jessie", "password": PW}, **JSON)
    assert len([m for m in mail.outbox if "New sign-in" in m.subject]) == 1  # a new one
