"""One middleware for everything under /api/:

1. Idle timeout. A session that has been quiet for SESSION_IDLE_SECONDS is ended.
2. Setup gate. Until a person has done what their role requires (verified email; for accountants also
   a verified phone and an authenticator app) every call except sign-in, security setup and privacy requests is refused.
3. SecurityHeaders (above) sets the response headers on every answer, API or web app file.
"""
import time

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse

from . import security

OPEN_PREFIXES = ("/api/auth/", "/api/security/", "/api/privacy/", "/api/health/")
LABEL = {"email": "verify your email address", "mfa": "turn on two-factor sign-in", "phone": "verify your phone number"}


def _join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


PAGE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
API_CSP = "default-src 'none'; frame-ancestors 'none'"


class SecurityHeaders:
    """Headers on every response, including the web app's own files, which WhiteNoise answers before ApiGuard runs.
    Sits above WhiteNoise in MIDDLEWARE for that reason."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        api = request.path.startswith("/api/")
        response.setdefault("Content-Security-Policy", API_CSP if api else PAGE_CSP)
        response.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=(), payment=(), usb=(), interest-cohort=()")
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "no-referrer")
        if api:
            response.setdefault("Cache-Control", "no-store")
        return response


class ApiGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        blocked = None
        if request.path.startswith("/api/") and request.user.is_authenticated:
            blocked = self._idle(request) or self._gate(request)
        response = blocked or self.get_response(request)
        return response

    def _idle(self, request):
        now = int(time.time())
        last = request.session.get("last_seen")
        if last is not None and now - int(last) > settings.SESSION_IDLE_SECONDS:
            logout(request)
            return JsonResponse({"error": "You were signed out after a period of inactivity. Sign in again.", "code": "idle"}, status=401)
        began = request.session.get("login_at")
        if began is not None and now - int(began) > settings.SESSION_COOKIE_AGE:  # saving the session renews its expiry, so the cap is kept here
            logout(request)
            return JsonResponse({"error": "You were signed out at the end of the working day. Sign in again.", "code": "idle"}, status=401)
        if last is None or now - int(last) >= 60:  # one session write a minute is enough
            request.session["last_seen"] = now
        return None

    def _gate(self, request):
        if not settings.SECURITY_GATE or request.path.startswith(OPEN_PREFIXES):
            return None
        todo = security.missing(request.user)
        if not todo:
            return None
        return JsonResponse({"error": "Before you continue, %s." % _join([LABEL[k] for k in todo]), "code": "security_setup", "missing": todo}, status=403)
