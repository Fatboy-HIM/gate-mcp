"""NoOnes and Paxful are csv_only: both marketplaces are closed (see research notes and guides)."""
from datetime import datetime, timezone

import pytest

from ceeledger_sources.connectors.noones import CONNECTOR as NOONES, NoOnesConnector
from ceeledger_sources.connectors.paxful import CONNECTOR as PAXFUL, PaxfulConnector
from ceeledger_sources.core import registry
from ceeledger_sources.core.errors import UnsupportedError
from ceeledger_sources.core.models import Kind

from .conftest import make_client

SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)
UNTIL = datetime(2026, 2, 1, tzinfo=timezone.utc)
CASES = [(NOONES, NoOnesConnector, "noones", "https://auth.noones.com/.well-known/openid-configuration"),
         (PAXFUL, PaxfulConnector, "paxful", "https://paxful.com/wind-down")]


@pytest.mark.parametrize("conn,cls,slug,ping_url", CASES)
def test_export_and_status(conn, cls, slug, ping_url):
    assert conn is cls and registry.get(slug) is cls
    assert cls.info.slug == slug and cls.info.status == "csv_only" and cls.info.category == "p2p"
    assert cls.info.supports == frozenset() and cls.info.auth_fields == ()


@pytest.mark.parametrize("conn,cls,slug,ping_url", CASES)
def test_no_network_and_no_credentials_for_verify_sync_fetch(conn, cls, slug, ping_url):
    http, t = make_client(lambda r: (200, {}))
    c = cls({}, http=http)
    v = c.verify()
    assert not v.ok and "CSV" in v.message
    res = c.sync(SINCE, UNTIL)
    assert res.events == [] and "CSV" in res.errors["all"] and res.source == slug
    with pytest.raises(UnsupportedError):
        list(c.fetch(Kind.P2P_ORDER, SINCE, UNTIL))
    assert t.requests == []


@pytest.mark.parametrize("conn,cls,slug,ping_url", CASES)
def test_ping_is_one_unauthenticated_get(conn, cls, slug, ping_url):
    http, t = make_client(lambda r: (200, {}))
    out = cls({}, http=http).ping()
    assert out["ok"] and out["csv_only"]
    (req,) = t.requests
    assert req.method == "GET" and req.url == ping_url and req.body is None
    assert "Authorization" not in req.headers


def test_closure_flags_in_ping_and_messages():
    http, _ = make_client(lambda r: (200, {}))
    assert NoOnesConnector({}, http=http).ping()["marketplace_closed"] is True
    assert PaxfulConnector({}, http=http).ping()["platform_shut_down"] is True
    assert "21 Aug 2026" in NoOnesConnector({}, http=http).verify().message
