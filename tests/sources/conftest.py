"""Shared test helpers. Connector tests run fully offline against recorded-shape fixtures."""
import json
import pathlib
from typing import Callable

from ceeledger_sources.core.http import HttpClient, HttpRequest, HttpResponse

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def load_fixture(slug: str, name: str):
    return json.loads((FIXTURES / slug / name).read_text())


class FakeTransport:
    """Records every request and answers from a handler ``fn(req) -> (status, json_or_text)``."""

    def __init__(self, handler: Callable[[HttpRequest], tuple]):
        self.handler, self.requests = handler, []

    def send(self, req: HttpRequest, timeout: float) -> HttpResponse:
        self.requests.append(req)
        status, body = self.handler(req)[:2]
        text = body if isinstance(body, str) else json.dumps(body)
        return HttpResponse(status, {}, text)


def make_client(handler) -> tuple[HttpClient, FakeTransport]:
    t = FakeTransport(handler)
    return HttpClient(t, sleep=lambda s: None, max_retries=0), t


FIXED_NOW = 1_700_000_000.123  # 2023-11-14T22:13:20.123Z, use as ``clock=lambda: FIXED_NOW``
