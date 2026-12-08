"""Tiny HTTP layer with an injectable transport so connectors are testable offline.

Signing needs the EXACT query string that is sent. Build the query string yourself
(``urllib.parse.urlencode``), sign it, and pass it in ``HttpRequest.query``. The transport
never re-encodes it.
"""
from __future__ import annotations

import json as _json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Protocol

from .errors import ApiError, AuthError, RateLimitError


@dataclass
class HttpRequest:
    method: str
    url: str                              # without query string
    query: str = ""                       # already URL-encoded, exactly as signed
    headers: dict[str, str] = field(default_factory=dict)
    body: Optional[str] = None            # exact body string that was signed (JSON text or form text)

    @property
    def full_url(self) -> str:
        return f"{self.url}?{self.query}" if self.query else self.url


@dataclass
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    text: str

    def json(self) -> Any:
        return _json.loads(self.text) if self.text else None


class Transport(Protocol):
    def send(self, req: HttpRequest, timeout: float) -> HttpResponse: ...


class RequestsTransport:
    """Default transport. Uses ``requests`` and sends the pre-encoded URL untouched."""

    def send(self, req: HttpRequest, timeout: float) -> HttpResponse:
        import requests  # imported lazily so tests do not need network libs

        r = requests.request(
            req.method, req.full_url, headers=req.headers,
            data=req.body.encode() if req.body is not None else None, timeout=timeout,
            allow_redirects=False,  # never forward signed headers to a redirect target
        )
        return HttpResponse(r.status_code, dict(r.headers), r.text)


class HttpClient:
    """Retry on 429/5xx with back-off, honour Retry-After, throttle to ``min_interval`` seconds."""

    def __init__(
        self,
        transport: Optional[Transport] = None,
        *,
        user_agent: str = "ceeledger-sources/0.1",
        timeout: float = 20.0,
        max_retries: int = 3,
        backoff: float = 0.8,
        min_interval: float = 0.0,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.transport = transport or RequestsTransport()
        self.user_agent, self.timeout = user_agent, timeout
        self.max_retries, self.backoff, self.min_interval = max_retries, backoff, min_interval
        self._sleep, self._mono = sleep, monotonic
        self._last = 0.0

    def send(self, req: HttpRequest) -> HttpResponse:
        req.headers.setdefault("User-Agent", self.user_agent)
        attempt = 0
        while True:
            wait = self.min_interval - (self._mono() - self._last)
            if wait > 0:
                self._sleep(wait)
            self._last = self._mono()
            resp = self.transport.send(req, self.timeout)
            if resp.status == 429 or resp.status >= 500:
                if attempt >= self.max_retries:
                    if resp.status == 429:
                        raise RateLimitError("rate limit still exceeded after retries", _retry_after(resp))
                    raise ApiError(resp.status, None, resp.text[:300])
                self._sleep(_retry_after(resp) or self.backoff * (2 ** attempt))
                attempt += 1
                continue
            if resp.status in (401, 403):
                raise AuthError(f"HTTP {resp.status}: {resp.text[:300]}")
            return resp


def _retry_after(resp: HttpResponse) -> Optional[float]:
    for k, v in resp.headers.items():
        if k.lower() == "retry-after":
            try:
                return float(v)
            except ValueError:
                return None
    return None
