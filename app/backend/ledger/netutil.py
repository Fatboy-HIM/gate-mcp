"""Who is really calling.

Behind a reverse proxy (Railway's edge, and Cloudflare in front of it) every request arrives from the proxy's
address, so REMOTE_ADDR is the same for everyone. Per-address limits and the security log would then treat all
visitors as one. The proxies append the caller's address to X-Forwarded-For. A caller can also send that header
themselves, and anything they write sits to the LEFT of what our proxies add, so we count in from the right:
CEELEDGER_PROXY_HOPS is the number of proxies we run behind (Railway only: 1; Cloudflare then Railway: 2).
Without CEELEDGER_BEHIND_PROXY=1 the header is ignored entirely.
"""
import ipaddress

from django.conf import settings


def _valid(text):
    try:
        return str(ipaddress.ip_address(text.strip()))
    except ValueError:
        return None


def client_ip(request):
    peer = _valid(request.META.get("REMOTE_ADDR", "")) or "?"
    if not getattr(settings, "BEHIND_PROXY", False):
        return peer
    parts = [p for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
    hops = max(1, int(getattr(settings, "PROXY_HOPS", 1)))
    if len(parts) < hops:
        return peer  # fewer addresses than proxies: the header is not trustworthy, fall back to the peer
    return _valid(parts[-hops]) or peer
