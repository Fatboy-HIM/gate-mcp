"""Account security: one-time codes for email and phone, authenticator-app (TOTP) sign-in with recovery codes,
the setup gate, fresh-password checks and the security event log.

Rules this module keeps:
- A code is six digits, lives ten minutes, allows five wrong tries, and only its HMAC is stored.
- A new code voids the old one. Codes cannot be requested more than once a minute or five times an hour.
- An authenticator code (RFC 6238, 30-second steps, one step of drift either side) works once: the step is recorded.
- Recovery codes are 12 random characters, shown once, stored as HMACs, and burn on use.
- Wrong answers are the same whether or not the thing they were checked against exists.
"""
import hashlib
import hmac
import re
import secrets
import time
from datetime import date, timedelta

import pyotp
import segno
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import sms
from .models import Membership, Profile, SecurityEvent, VerificationCode
from .services import Refused

CODE_TTL = timedelta(minutes=10)
MAX_TRIES = 5
RESEND_GAP = timedelta(seconds=60)
MAX_PER_HOUR = 5
ISSUER = "Cee Ledger"
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alikes: i l o 0 1
RECOVERY_COUNT = 10
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s.]{2,}$")


def profile(user):
    return Profile.objects.get_or_create(user=user)[0]


def _mac(*parts):
    return hmac.new(settings.SECRET_KEY.encode(), "|".join(str(p) for p in parts).encode(), hashlib.sha256).hexdigest()


# ── the caller's address ──
def client_ip(request):
    """The address of the person's device. Behind a reverse proxy, REMOTE_ADDR is the proxy, so every visitor would share one
    address: sign-in limits would then hit everyone at once and the security log would name the proxy. When the operator says
    how many proxies stand in front (CEELEDGER_TRUSTED_PROXIES), the address is read from X-Forwarded-For, counting from the
    right, so a value the visitor typed into that header is never trusted. ASVS 5.0 V7 and OWASP's guidance on IP addresses."""
    if request is None:
        return None
    hops = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    if hops:
        chain = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
        if len(chain) >= hops:
            return chain[-hops][:45]
    return (request.META.get("REMOTE_ADDR") or "")[:45] or None


# ── events ──
def log_event(request, user, kind, username=None):
    ip = client_ip(request)
    agent = (request.META.get("HTTP_USER_AGENT", "") if request is not None else "")[:160]
    SecurityEvent.objects.create(user=user, username=username or (user.get_username() if user else ""), kind=kind, ip=ip, agent=agent)


# ── contact details ──
def normalise_email(raw):
    email = str(raw or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise Refused("Enter a full email address, such as name@example.com.", "invalid")
    return email


def normalise_phone(raw):
    """Nigerian numbers may be typed 0803..., 234803... or +234803...; anything else must be +country code."""
    s = re.sub(r"[ \-().]", "", str(raw or ""))
    if re.fullmatch(r"0[789][01]\d{8}", s):
        s = "+234" + s[1:]
    elif re.fullmatch(r"234[789][01]\d{8}", s):
        s = "+" + s
    if not re.fullmatch(r"\+[1-9]\d{7,14}", s):
        raise Refused("Enter the number with its country code, for example +2348012345678.", "invalid")
    return s


def mask_email(email):
    if "@" not in email:
        return ""
    name, host = email.split("@", 1)
    return (name[:1] + "•" * max(1, min(len(name) - 1, 6))) + "@" + host


def mask_phone(phone):
    return "" if not phone else phone[:4] + "•" * max(2, len(phone) - 7) + phone[-3:]


def email_verified(user):
    p = profile(user)
    return bool(user.email) and p.email_verified_at is not None and p.email_verified_for == user.email.lower()


def phone_verified(user):
    p = profile(user)
    return bool(p.phone) and p.phone_verified_at is not None


def mfa_enabled(user):
    return profile(user).mfa_enabled_at is not None


# ── one-time codes ──
def _issue(user, channel, target):
    now = timezone.now()
    base = VerificationCode.objects.filter(user=user, channel=channel)
    last = base.order_by("-id").first()
    if last and now - last.created_at < RESEND_GAP:
        raise Refused("Wait a minute before asking for another code.", "too_soon")
    if base.filter(created_at__gte=now - timedelta(hours=1)).count() >= MAX_PER_HOUR:
        raise Refused("Too many codes asked for. Try again in an hour.", "too_many")
    code = "%06d" % secrets.randbelow(10 ** 6)
    with transaction.atomic():
        base.filter(used_at__isnull=True).update(used_at=now)  # void older codes
        VerificationCode.objects.create(user=user, channel=channel, target=target, expires_at=now + CODE_TTL,
                                        code_hash=_mac("code", user.pk, channel, target, code))
    return code


def send_email_code(user, raw_email, request=None):
    email = normalise_email(raw_email)
    p = profile(user)
    if request is not None and email != (user.email or "").lower() and email_verified(user):
        require_fresh(request)  # replacing a verified address takes over where codes and invitations go, so confirm it is you
    code = _issue(user, "email", email)
    if user.email.lower() != email:
        user.email = email
        user.save(update_fields=["email"])
        p.email_verified_at, p.email_verified_for = None, ""
        p.save(update_fields=["email_verified_at", "email_verified_for"])
    send_mail("Your Cee Ledger code",
              "Your Cee Ledger code is %s.\n\nIt works for 10 minutes. If you did not ask for it, you can ignore this message: "
              "the code on its own cannot sign anyone in." % code,
              None, [email], fail_silently=False)
    return mask_email(email)


def send_phone_code(user, raw_phone, request=None):
    phone = normalise_phone(raw_phone)
    p = profile(user)
    if request is not None and phone != p.phone and phone_verified(user):
        require_fresh(request)
    code = _issue(user, "phone", phone)
    try:
        sms.send_sms(phone, "Cee Ledger code: %s. It works for 10 minutes. Never share it." % code)
    except sms.SmsError as e:
        VerificationCode.objects.filter(user=user, channel="phone", used_at__isnull=True).update(used_at=timezone.now())
        raise Refused(str(e), "sms_unavailable") from None
    if p.phone != phone:
        p.phone, p.phone_verified_at = phone, None
        p.save(update_fields=["phone", "phone_verified_at"])
    return mask_phone(phone)


def _check(user, channel, target, code):
    now = timezone.now()
    vc = (VerificationCode.objects.filter(user=user, channel=channel, used_at__isnull=True, expires_at__gt=now).order_by("-id").first())
    if vc is None:
        raise Refused("That code has expired. Ask for a new one.", "expired")
    VerificationCode.objects.filter(pk=vc.pk).update(attempts=F("attempts") + 1)
    vc.refresh_from_db()
    if vc.attempts > MAX_TRIES:
        VerificationCode.objects.filter(pk=vc.pk).update(used_at=now)
        raise Refused("Too many wrong tries. Ask for a new code.", "too_many_tries")
    good = hmac.compare_digest(vc.code_hash, _mac("code", user.pk, channel, vc.target, str(code).strip()))
    if not good or vc.target != target:
        raise Refused("That code is not right.", "wrong_code")
    VerificationCode.objects.filter(pk=vc.pk, used_at__isnull=True).update(used_at=now)


def confirm_email(user, code):
    if not user.email:
        raise Refused("Add your email address first.", "invalid")
    _check(user, "email", user.email.lower(), code)
    Profile.objects.filter(user=user).update(email_verified_at=timezone.now(), email_verified_for=user.email.lower())


def confirm_phone(user, code):
    p = profile(user)
    if not p.phone:
        raise Refused("Add your phone number first.", "invalid")
    _check(user, "phone", p.phone, code)
    Profile.objects.filter(user=user).update(phone_verified_at=timezone.now())


# ── authenticator app ──
def qr_svg(uri):
    return segno.make(uri, error="m").svg_inline(scale=5, border=2, dark="#111111", light="#ffffff", omitsize=False)


def start_mfa(user):
    p = profile(user)
    if p.mfa_enabled_at:
        raise Refused("Two-factor sign-in is already on.", "already_on")
    secret = pyotp.random_base32()
    Profile.objects.filter(pk=p.pk).update(mfa_pending=secret)
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.get_username(), issuer_name=ISSUER)
    return {"secret": secret, "uri": uri, "qr_svg": qr_svg(uri)}


def _totp_ok(p, secret, code):
    """True if `code` is valid now and was not used before. Records the step so it cannot be replayed."""
    code = re.sub(r"\s", "", str(code or ""))
    if not re.fullmatch(r"\d{6}", code):
        return False
    totp = pyotp.TOTP(secret)
    now = int(time.time())
    for drift in (-1, 0, 1):
        at = now + drift * 30
        if hmac.compare_digest(totp.at(at), code):
            step = at // 30
            return Profile.objects.filter(pk=p.pk, mfa_last_step__lt=step).update(mfa_last_step=step) == 1
    return False


def new_recovery_codes():
    codes = ["-".join("".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(4)) for _ in range(3)) for _ in range(RECOVERY_COUNT)]
    return codes, [_mac("recovery", c.replace("-", "")) for c in codes]


def confirm_mfa(user, code):
    p = profile(user)
    if not p.mfa_pending:
        raise Refused("Start the setup again to get a new key.", "not_started")
    if not _totp_ok(p, p.mfa_pending, code):
        raise Refused("That code is not right. Check the time on your phone and try the next code.", "wrong_code")
    codes, hashes = new_recovery_codes()
    Profile.objects.filter(pk=p.pk).update(mfa_secret=p.mfa_pending, mfa_pending="", mfa_enabled_at=timezone.now(), recovery_hashes=hashes)
    return codes


def regenerate_recovery(user):
    p = profile(user)
    if not p.mfa_enabled_at:
        raise Refused("Turn on two-factor sign-in first.", "not_on")
    codes, hashes = new_recovery_codes()
    Profile.objects.filter(pk=p.pk).update(recovery_hashes=hashes)
    return codes


# Six-digit codes have a million values and three are valid at any moment. A short window alone still allows thousands of
# guesses a day, so wrong codes are also counted over a day; past the cap, second-factor checks stop until the day is up
# (NIST SP 800-63B-4 s.3.2.2 asks for at most 100 failed attempts on one account; this keeps well under it).
CODE_FAILS_PER_DAY = 20


def second_factor_locked(user):
    from django.core.cache import cache
    return int(cache.get("2fa-fails:%s" % user.pk, 0)) >= CODE_FAILS_PER_DAY


def _count_code_fail(user):
    from django.core.cache import cache
    key = "2fa-fails:%s" % user.pk
    cache.add(key, 0, 24 * 3600)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, 24 * 3600)


def verify_second_factor(user, code):
    """An authenticator code or an unused recovery code. Returns 'totp', 'recovery' or None."""
    p = profile(user)
    if not p.mfa_enabled_at or second_factor_locked(user):
        return None
    how = _verify_second_factor(p, code)
    if how is None:
        _count_code_fail(user)
    return how


def _verify_second_factor(p, code):
    if _totp_ok(p, p.mfa_secret, code):
        return "totp"
    clean = re.sub(r"[\s-]", "", str(code or "")).lower()
    if len(clean) == 12:
        mine = _mac("recovery", clean)
        with transaction.atomic():
            fresh = Profile.objects.select_for_update().get(pk=p.pk)
            for h in fresh.recovery_hashes:
                if hmac.compare_digest(h, mine):
                    fresh.recovery_hashes = [x for x in fresh.recovery_hashes if x != h]
                    fresh.save(update_fields=["recovery_hashes"])
                    return "recovery"
    return None


def disable_mfa(user):
    if required(user)["mfa"]:
        raise Refused("Accountants must keep two-factor sign-in on because they approve filings.", "required")
    Profile.objects.filter(user=user).update(mfa_secret="", mfa_pending="", mfa_enabled_at=None, mfa_last_step=0, recovery_hashes=[])


# ── what a person must have set up ──
def required(user):
    is_accountant = Membership.objects.filter(user=user, role="accountant", revoked=False).exclude(access_ends__lt=timezone.localdate()).exists()
    return {"email": True,
            "phone": bool(is_accountant and settings.REQUIRE_PHONE_FOR_ACCOUNTANTS and settings.SMS_BACKEND != "disabled"),
            "mfa": bool(is_accountant and settings.REQUIRE_MFA_FOR_ACCOUNTANTS)}


def missing(user):
    need = required(user)
    have = {"email": email_verified(user), "phone": phone_verified(user), "mfa": mfa_enabled(user)}
    return [k for k in ("email", "mfa", "phone") if need[k] and not have[k]]


def status(user):
    p = profile(user)
    return {
        "email": {"address": mask_email(user.email), "verified": email_verified(user)},
        "phone": {"number": mask_phone(p.phone), "verified": phone_verified(user), "available": settings.SMS_BACKEND != "disabled"},
        "mfa": {"enabled": p.mfa_enabled_at is not None, "recovery_left": len(p.recovery_hashes)},
        "required": required(user),
        "missing": missing(user),
        "password_changed_at": p.password_changed_at,
        "events": [{"kind": e.kind, "at": e.at, "ip": e.ip, "agent": e.agent} for e in SecurityEvent.objects.filter(user=user)[:12]],
    }


# ── staff ──
def require_staff(request, what="do this"):
    """Staff tools (rates, breaches, requests about personal data, retention) handle everyone's data. They need a
    staff account and, unless the company turns it off, two-factor sign-in on that account."""
    from rest_framework.exceptions import PermissionDenied
    if not request.user.is_staff:
        raise PermissionDenied("Only staff can %s." % what)
    if settings.REQUIRE_MFA_FOR_STAFF and not mfa_enabled(request.user):
        raise Refused("Turn on two-factor sign-in before using staff tools.", "required")


# ── fresh checks for sensitive actions ──
def mark_fresh(request):
    request.session["fresh_at"] = int(time.time())


def require_fresh(request):
    if int(time.time()) - int(request.session.get("fresh_at", 0)) > settings.FRESH_AUTH_SECONDS:
        raise Refused("For your protection, confirm your password to continue.", "reauth")
