"""Ceilings on request volume. Cloudflare's rate-limiting guidance counts per client address and per account;
these do the same inside the app, so the limit still holds if the app is reached without Cloudflare in front."""
from rest_framework.throttling import SimpleRateThrottle

from .netutil import client_ip


class PerUser(SimpleRateThrottle):
    scope = "user"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class PerAddress(SimpleRateThrottle):
    scope = "address"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": client_ip(request)}
