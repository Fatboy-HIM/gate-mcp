"""Password check against known breaches (OWASP ASVS 6.2.12, NIST SP 800-63B-4).

Uses the Have I Been Pwned range API in its k-anonymity form: only the first five characters of the password's SHA-1
hash leave the server, never the password or the full hash, and padding hides how many matches there are. If the service
cannot be reached the password is accepted: sign-in and password changes must not depend on a third party being up.
"""
import hashlib
import logging
import urllib.request

from django.core.exceptions import ValidationError

log = logging.getLogger(__name__)
URL = "https://api.pwnedpasswords.com/range/"


def pwned_count(password, fetch=None):
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()  # noqa: S324  (the API is defined on SHA-1)
    prefix, suffix = digest[:5], digest[5:]
    try:
        if fetch is None:
            req = urllib.request.Request(URL + prefix, headers={"Add-Padding": "true", "User-Agent": "ceeledger-password-check"})
            with urllib.request.urlopen(req, timeout=3) as r:  # noqa: S310  (fixed https URL)
                body = r.read().decode("ascii", "replace")
        else:
            body = fetch(prefix)
    except Exception:
        log.warning("breached-password check unavailable; password accepted")
        return 0
    for line in body.splitlines():
        h, _, n = line.partition(":")
        if h.strip().upper() == suffix:
            return int(n.strip() or 0)
    return 0


class BreachedPasswordValidator:
    def validate(self, password, user=None):
        if pwned_count(password) > 0:
            raise ValidationError("This password has appeared in a known data breach. Choose a different one.", code="password_breached")

    def get_help_text(self):
        return "Your password must not appear in known data breaches."
