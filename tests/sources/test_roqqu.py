"""Roqqu is csv_only: no history API exists in the official docs (see research notes)."""
from datetime import datetime, timezone

import pytest

from ceeledger_sources.connectors.roqqu import CONNECTOR, RoqquConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import UnsupportedError
from ceeledger_sources.core.models import Kind

from .conftest import make_client

SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 2, 1, tzinfo=timezone.utc)


def test_export_and_status():
    assert CONNECTOR is RoqquConnector
    assert CONNECTOR.info.slug == "roqqu" and CONNECTOR.info.status == "csv_only"
    assert CONNECTOR.info.supports == frozenset() and CONNECTOR.info.auth_fields == ()
    assert registry.get("roqqu") is RoqquConnector


def test_no_network_for_verify_sync_fetch():
    http, t = make_client(lambda r: (200, {}))
    c = RoqquConnector({}, http=http)
    v = c.verify()
    assert not v.ok and "CSV" in v.message
    res = c.sync(SINCE, UNTIL)
    assert res.events == [] and "CSV" in res.errors["all"]
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.TRADE, SINCE, UNTIL))
    assert t.requests == []


def test_ping_is_a_single_unauthenticated_get():
    http, t = make_client(lambda r: (200, {"status": "success", "message": "prices retrieved", "data": {}}))
    out = RoqquConnector({}, http=http).ping()
    assert out["ok"] and out["csv_only"]
    (req,) = t.requests
    assert req.method == "GET" and req.url == "https://api.roqqu.com/prod/v1/prices"
    assert "Authorization" not in req.headers
