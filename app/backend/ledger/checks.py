"""System checks for settings combinations that would leave a deployment unusable or quietly weaker."""
from django.conf import settings
from django.core.checks import Error, Warning, register


@register(deploy=True)
def deployment_security(app_configs, **kwargs):
    found = []
    if settings.EMAIL_BACKEND.endswith("dummy.EmailBackend"):
        found.append(Error("No email server is configured, so nobody can verify an address or sign in to a protected account.",
                           hint="Set CEELEDGER_EMAIL_HOST (and _USER, _PASSWORD, _PORT).", id="ledger.E001"))
    if not settings.SECURITY_GATE:
        found.append(Warning("The security gate is off: people can use the app without verified contact details or two-factor sign-in.",
                             hint="Remove CEELEDGER_SECURITY_GATE=0.", id="ledger.W001"))
    if settings.SECURITY_GATE and settings.REQUIRE_PHONE_FOR_ACCOUNTANTS and settings.SMS_BACKEND == "disabled":
        found.append(Warning("Accountants must verify a phone number, but no text-message sender is connected, so they cannot finish setup.",
                             hint="Connect a sender in ledger/sms.py, or set CEELEDGER_REQUIRE_PHONE=0 on purpose and note it in the privacy notice.",
                             id="ledger.W002"))
    if "DatabaseCache" not in settings.CACHES["default"]["BACKEND"] and "Redis" not in settings.CACHES["default"]["BACKEND"] and "Memcached" not in settings.CACHES["default"]["BACKEND"]:
        found.append(Warning("Sign-in throttling uses a per-process cache, so each worker counts wrong passwords separately.",
                             hint="Use a shared cache (database, Redis or Memcached).", id="ledger.W003"))
    return found
