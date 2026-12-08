"""NoOnes: CSV-only connector (P2P marketplace closed 21 Aug 2026).

NoOnes' own help centre ("An Important Update: NoOnes Is Winding Down",
https://help.noones.com/portal/en/kb/articles/an-important-update-noones-is-winding-down) says the
P2P marketplace closed on Friday 21 August 2026, 23:59 UTC, and that the platform then becomes
withdrawal-only (sign in, view balances, withdraw, contact support; no trading).

The API docs (https://dev.noones.com/documentation/directAccess) still describe an OAuth2
client-credentials flow and ``POST /noones/v1/trade/completed``, but (a) every data call there is a
POST, which this code base does not allow apart from a token request, and (b) nobody can confirm the
API still answers on a withdrawal-only platform. So no API client is shipped: the user recovers the
history from NoOnes' own exports and imports the CSV. Research notes keep the documented flow in case
that is ever revisited.

This connector never makes an authenticated call. ``ping`` is one public GET.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Iterator, Optional

from ..core.base import Connector
from ..core.errors import UnsupportedError
from ..core.http import HttpRequest
from ..core.models import Kind, LedgerEvent, SourceInfo, SyncResult, VerifyResult

CSV_MESSAGE = ("NoOnes closed its P2P marketplace on 21 Aug 2026 and is withdrawal-only, so there is no "
               "live trade feed to connect. Export your trade history from your NoOnes account and "
               "import the CSV instead (see docs/sources/noones.md).")


class NoOnesConnector(Connector):
    info = SourceInfo(
        slug="noones",
        name="NoOnes (closed)",
        docs_url="https://help.noones.com/portal/en/kb/articles/an-important-update-noones-is-winding-down",
        auth_fields=(),
        required_permissions=(),
        supports=frozenset(),
        p2p="none",
        ip_whitelist="none",
        history_limits="Not applicable: CSV import only. P2P closed 2026-08-21; account is withdrawal-only.",
        region_notes="Was widely used in Nigeria and Ghana. Sanctions-related wind-down; transfers to "
                     "centralised exchanges may be delayed or rejected by those exchanges.",
        status="csv_only",
        category="p2p",
    )
    default_base_url = "https://auth.noones.com"

    def ping(self) -> dict:
        # Public OpenID discovery document; reachability only. No key involved.
        resp = self.http.send(HttpRequest("GET", f"{self.base_url}/.well-known/openid-configuration",
                                          headers={"Accept": "application/json"}))
        return {"ok": resp.status < 400, "status": resp.status, "csv_only": True, "marketplace_closed": True}

    def verify(self) -> VerifyResult:
        return VerifyResult(ok=False, message=CSV_MESSAGE, warnings=[
            "Do NOT create or paste a NoOnes API key or client secret into CeeLedger. The API keys on "
            "NoOnes can carry trade-release and wallet rights, and nothing here would use them."])

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        raise UnsupportedError(CSV_MESSAGE)

    def sync(self, since: datetime, until: datetime, kinds: Optional[Iterable[Kind]] = None) -> SyncResult:
        res = SyncResult(source="noones", since=since, until=until)
        res.errors["all"] = CSV_MESSAGE
        return res


CONNECTOR = NoOnesConnector
