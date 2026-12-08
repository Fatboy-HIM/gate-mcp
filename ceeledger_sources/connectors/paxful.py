"""Paxful: CSV-only connector (platform shut down).

Paxful's own announcement (https://paxful.com/blog/paxful-closure-announcement) says it would wind
down all operations by 1 Nov 2025, and https://paxful.com/wind-down now reads "Paxful has shut down.
Withdraw all funds as soon as possible." A developer portal page (developers.paxful.com) is still
served, but the copy we could read was a cache from June 2025, before the shutdown, so it is no
evidence that any API still answers. Paxful's API data calls were POSTs in any case.

No API client is shipped. The user recovers history from whatever exports, e-mails and bank
statements they still hold (see docs/sources/paxful.md) and imports a CSV.

This connector never makes an authenticated call. ``ping`` is one public GET of the wind-down page.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Iterator, Optional

from ..core.base import Connector
from ..core.errors import UnsupportedError
from ..core.http import HttpRequest
from ..core.models import Kind, LedgerEvent, SourceInfo, SyncResult, VerifyResult

CSV_MESSAGE = ("Paxful has shut down (announced wind-down by 1 Nov 2025), so there is no live trade feed "
               "to connect. Recover your trade history from any export, e-mail receipt or bank "
               "statement you still have and import it as a CSV (see docs/sources/paxful.md).")


class PaxfulConnector(Connector):
    info = SourceInfo(
        slug="paxful",
        name="Paxful (shut down)",
        docs_url="https://paxful.com/blog/paxful-closure-announcement",
        auth_fields=(),
        required_permissions=(),
        supports=frozenset(),
        p2p="none",
        ip_whitelist="none",
        history_limits="Not applicable: CSV import only. Platform shut down.",
        region_notes="Formerly the largest P2P marketplace for Nigerian traders; closed in 2025.",
        status="csv_only",
        category="p2p",
    )
    default_base_url = "https://paxful.com"

    def ping(self) -> dict:
        # Public page; reachability only. A 200 here does NOT mean trading or an API is available.
        resp = self.http.send(HttpRequest("GET", f"{self.base_url}/wind-down", headers={"Accept": "text/html"}))
        return {"ok": resp.status < 400, "status": resp.status, "csv_only": True, "platform_shut_down": True}

    def verify(self) -> VerifyResult:
        return VerifyResult(ok=False, message=CSV_MESSAGE, warnings=[
            "Do NOT enter a Paxful password or API key anywhere except paxful.com itself."])

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        raise UnsupportedError(CSV_MESSAGE)

    def sync(self, since: datetime, until: datetime, kinds: Optional[Iterable[Kind]] = None) -> SyncResult:
        res = SyncResult(source="paxful", since=since, until=until)
        res.errors["all"] = CSV_MESSAGE
        return res


CONNECTOR = PaxfulConnector
