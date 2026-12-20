"""Sign-in and account-security endpoints.

Sign-in is two steps when a person has an authenticator app:
  POST /api/auth/login/       username + password  ->  {"step": "done"} or {"step": "code"}
  POST /api/auth/login/code/  authenticator or recovery code  ->  {"step": "done"}
The first step does not sign anyone in when a second factor is on. It only remembers, in the session,
that the password was right, for five minutes.
"""
import hashlib
import json
import time

from django.contrib.auth import authenticate, get_user_model, login, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import security
from .services import Refused
from django.contrib.sessions.models import Session
from .netutil import client_ip
from .views import handled

PENDING_SECONDS = 300
LOCK_AFTER = 10          # wrong passwords for one username within the window
LOCK_WINDOW = 15 * 60


def _hit(key, window):
    cache.add(key, 0, window)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, window)
        return 1


def _body(request):
    try:
        data = json.loads(request.body or b"{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _complete(request, user):
    login(request, user)  # also issues a new session key
    request.session["last_seen"] = request.session["login_at"] = int(time.time())
    request.session["agent"] = request.META.get("HTTP_USER_AGENT", "")[:160]
    request.session["ip"] = client_ip(request)
    security.notify_new_device(request, user)
    security.mark_fresh(request)
    cache.delete("fails:" + user.get_username().lower())
    security.log_event(request, user, "login_ok")
    return JsonResponse({"step": "done", "username": user.get_username()})


@require_POST
@csrf_protect
def login_view(request):
    body = _body(request)
    username, password = str(body.get("username", ""))[:150], str(body.get("password", ""))[:1024]
    key = username.lower()
    if _hit("login:%s:%s" % (client_ip(request), key), 60) > 10:
        return JsonResponse({"error": "Too many attempts. Wait a minute and try again.", "code": "throttled"}, status=429)
    if int(cache.get("fails:" + key, 0)) >= LOCK_AFTER:
        return JsonResponse({"error": "This account is locked for 15 minutes after too many wrong passwords.", "code": "account_locked"}, status=429)
    user = authenticate(request, username=username, password=password)
    if user is None:
        _hit("fails:" + key, LOCK_WINDOW)
        known = get_user_model().objects.filter(username__iexact=username).values_list("username", flat=True).first()
        security.log_event(request, None, "login_failed", username=known or "(no such account)")
        return JsonResponse({"error": "Wrong username or password.", "code": "invalid"}, status=400)
    if security.mfa_enabled(user):
        request.session.cycle_key()
        request.session["pending_user"] = user.pk
        request.session["pending_at"] = int(time.time())
        return JsonResponse({"step": "code"})
    return _complete(request, user)


@require_POST
@csrf_protect
def login_code_view(request):
    pk, at = request.session.get("pending_user"), request.session.get("pending_at")
    if not pk or int(time.time()) - int(at or 0) > PENDING_SECONDS:
        request.session.flush()
        return JsonResponse({"error": "Your sign-in timed out. Start again.", "code": "timeout"}, status=400)
    if _hit("code:%s" % pk, PENDING_SECONDS) > 5:
        request.session.flush()
        return JsonResponse({"error": "Too many wrong codes. Start again in a few minutes.", "code": "account_locked"}, status=429)
    user = get_user_model().objects.filter(pk=pk).first()
    how = security.verify_second_factor(user, _body(request).get("code")) if user else None
    if not how:
        security.log_event(request, user, "login_code_failed")
        return JsonResponse({"error": "That code is not right.", "code": "wrong_code"}, status=400)
    for k in ("pending_user", "pending_at"):
        request.session.pop(k, None)
    if how == "recovery":
        security.log_event(request, user, "recovery_code_used")
    return _complete(request, user)


# ── signed-in endpoints ──
@api_view(["POST"])
@handled
def reauth(request):
    """Confirm the password (and a code, if two-factor is on) to unlock sensitive actions for ten minutes."""
    if _hit("reauth:%s" % request.user.pk, 600) > 10:
        raise Refused("Too many attempts. Wait a few minutes.", "throttled")
    if not request.user.check_password(str(request.data.get("password", ""))[:1024]):
        security.log_event(request, request.user, "reauth_failed")
        raise Refused("That password is not right.", "invalid")
    if security.mfa_enabled(request.user) and not str(request.data.get("code") or "").strip():
        raise Refused("Enter the six-digit code from your authenticator app as well as your password.", "code_needed")
    if security.mfa_enabled(request.user) and not security.verify_second_factor(request.user, request.data.get("code")):
        security.log_event(request, request.user, "reauth_failed")
        raise Refused("That code is not right. If you just signed in, wait for the next one.", "wrong_code")
    security.mark_fresh(request)
    return Response({"ok": True})


@api_view(["POST"])
@handled
def change_password(request):
    if _hit("pwchange:%s" % request.user.pk, 600) > 10:
        raise Refused("Too many attempts. Wait a few minutes.", "throttled")
    old, new = str(request.data.get("old_password", ""))[:1024], str(request.data.get("new_password", ""))[:1024]
    if not request.user.check_password(old):
        raise Refused("Your current password is not right.", "invalid")
    try:
        validate_password(new, request.user)
    except DjangoValidationError as e:
        raise Refused(" ".join(e.messages), "weak_password") from None
    if request.user.check_password(new):
        raise Refused("Choose a password you have not used for this account.", "weak_password")
    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)  # keeps this session, ends every other one
    security.profile(request.user)
    security.Profile.objects.filter(user=request.user).update(password_changed_at=timezone.now())
    security.log_event(request, request.user, "password_changed")
    return Response({"ok": True})


def _sid(key):
    """A public handle for a session: the key itself is the credential and is never sent to anyone."""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _user_sessions(user):
    for sess in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        data = sess.get_decoded()
        if data.get("_auth_user_id") == str(user.pk):
            yield sess, data


@api_view(["GET"])
def list_sessions(request):
    """Where this account is signed in (ASVS 7.5.2)."""
    mine = request.session.session_key
    rows = [{"id": _sid(s.session_key), "current": s.session_key == mine, "device": d.get("agent", ""), "ip": d.get("ip", ""),
             "signed_in_at": d.get("login_at"), "last_seen": d.get("last_seen")} for s, d in _user_sessions(request.user)]
    return Response(sorted(rows, key=lambda r: -(r["last_seen"] or 0)))


@api_view(["POST"])
@handled
def end_session(request, sid):
    security.require_fresh(request)
    for s, _ in _user_sessions(request.user):
        if _sid(s.session_key) == sid:
            if s.session_key == request.session.session_key:
                raise Refused("That is this device. Use sign out instead.", "invalid")
            s.delete()
            security.log_event(request, request.user, "other_sessions_ended")
            return Response({"ended": 1})
    raise Refused("That sign-in is already over.", "not_found")


@api_view(["POST"])
@handled
def end_other_sessions(request):
    """Sign this account out of every other browser and device (OWASP ASVS 7.5.2, 7.4.3). Needs a recent password check."""
    security.require_fresh(request)
    mine, ended = request.session.session_key, 0
    for sess, _ in list(_user_sessions(request.user)):
        if sess.session_key != mine:
            sess.delete()
            ended += 1
    security.log_event(request, request.user, "other_sessions_ended")
    return Response({"ended": ended})


@api_view(["POST"])
@handled
def staff_end_sessions(request, uid):
    """Staff can end every session of one user, for a lost device or a leaver (ASVS 7.4.5). Needs a fresh password check."""
    security.require_staff(request, "end another person's sessions")
    security.require_fresh(request)
    target = get_user_model().objects.filter(pk=uid).first()
    if target is None:
        raise Refused("No such user.", "not_found")
    ended = 0
    for sess, _ in list(_user_sessions(target)):
        sess.delete()
        ended += 1
    security.log_event(request, target, "sessions_ended_by_staff")
    return Response({"ended": ended})


@api_view(["GET"])
def security_status(request):
    return Response(security.status(request.user))


@api_view(["POST"])
@handled
def email_send(request):
    masked = security.send_email_code(request.user, request.data.get("email"))
    security.log_event(request, request.user, "email_code_sent")
    return Response({"sent_to": masked})


@api_view(["POST"])
@handled
def email_verify(request):
    security.confirm_email(request.user, request.data.get("code"))
    security.log_event(request, request.user, "email_verified")
    return Response({"ok": True})


@api_view(["POST"])
@handled
def phone_send(request):
    masked = security.send_phone_code(request.user, request.data.get("phone"))
    security.log_event(request, request.user, "phone_code_sent")
    return Response({"sent_to": masked})


@api_view(["POST"])
@handled
def phone_verify(request):
    security.confirm_phone(request.user, request.data.get("code"))
    security.log_event(request, request.user, "phone_verified")
    return Response({"ok": True})


@api_view(["POST"])
@handled
def mfa_start(request):
    security.require_fresh(request)
    return Response(security.start_mfa(request.user))


@api_view(["POST"])
@handled
def mfa_confirm(request):
    codes = security.confirm_mfa(request.user, request.data.get("code"))
    security.log_event(request, request.user, "mfa_enabled")
    return Response({"recovery_codes": codes})


@api_view(["POST"])
@handled
def mfa_recovery(request):
    security.require_fresh(request)
    codes = security.regenerate_recovery(request.user)
    security.log_event(request, request.user, "recovery_codes_renewed")
    return Response({"recovery_codes": codes})


@api_view(["POST"])
@handled
def mfa_disable(request):
    security.require_fresh(request)
    security.disable_mfa(request.user)
    security.log_event(request, request.user, "mfa_disabled")
    return Response({"ok": True})
