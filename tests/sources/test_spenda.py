from datetime import datetime, timezone

import pytest

from ceeledger_sources.connectors import spenda
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import UnsupportedError
from ceeledger_sources.core.models import Kind

from .conftest import make_client

UTC = timezone.utc
SINCE, UNTIL = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC)


def make():
    http, transport = make_client(lambda r: (500, "must not be called"))
    return spenda.CONNECTOR({}, http=http), transport


def test_registered_as_csv_only():
    assert registry.discover()["spenda"] is spenda.SpendaConnector
    info = spenda.CONNECTOR.info
    assert info.slug == "spenda" and info.status == "csv_only"
    assert info.auth_fields == () and info.supports == frozenset()
    assert "no public" in spenda.__doc__.lower()


def test_ping_verify_fetch_raise_unsupported_without_network():
    c, transport = make()
    with pytest.raises(UnsupportedError):
        c.ping()
    with pytest.raises(UnsupportedError):
        c.verify()
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.FIAT_WITHDRAWAL, SINCE, UNTIL))
    assert transport.requests == []


def test_sync_returns_empty_result_and_makes_no_requests():
    c, transport = make()
    res = c.sync(SINCE, UNTIL)
    assert res.events == [] and res.source == "spenda"
    assert transport.requests == []


def test_explicit_kind_reports_error_not_crash():
    c, _ = make()
    res = c.sync(SINCE, UNTIL, kinds=[Kind.FIAT_DEPOSIT])
    assert "fiat_deposit" in res.errors
