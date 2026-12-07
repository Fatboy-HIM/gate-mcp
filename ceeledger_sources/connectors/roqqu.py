"""Roqqu: CSV-only placeholder connector.

Roqqu's public developer API (https://developers.roqqu.com, base https://api.roqqu.com/prod/v1/) is a
merchant wallet-infrastructure API: market prices, blockchain look-ups, wallet-address generation,
send/receive of tokens, BVN/NIN/bank checks and airtime/data/cable/electricity bill payments. Its
index (https://developers.roqqu.com/llms.txt) lists NO endpoint that returns a retail user's trade,
order, deposit or withdrawal history, and its authorisation page says the one secret key "can perform
any API request to Roqqu without restriction" (no read-only scope).

So this connector never imports a user's history. It exists so the registry, the UI and
``python -m ceeledger_sources verify roqqu`` can say so plainly and send the user to the CSV importer.
It makes no authenticated call, ever.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Iterator, Optional

from ..core.base import Connector
from ..core.errors import UnsupportedError
from ..core.http import HttpClient, HttpRequest
from ..core.models import Kind, LedgerEvent, SourceInfo, SyncResult, VerifyResult

CSV_MESSAGE = ("Roqqu offers no public API for trade or transaction history, so there is nothing to "
               "connect. Export your statement from the Roqqu app and import the CSV instead.")


class RoqquConnector(Connector):
    info = SourceInfo(
        slug="roqqu",
        name="Roqqu",
        docs_url="https://developers.roqqu.com",
        auth_fields=(),
        required_permissions=(),
        supports=frozenset(),
        p2p="none",
        ip_whitelist="none",
        history_limits="Not applicable: CSV import only.",
        region_notes="Nigeria-first exchange.",
        status="csv_only",
        category="exchange",
    )
    default_base_url = "https://api.roqqu.com/prod/v1"

    def ping(self) -> dict:
        # GET /prices is documented with `security: []` (public). Reachability only.
        resp = self.http.send(HttpRequest("GET", f"{self.base_url}/prices", headers={"Accept": "application/json"}))
        return {"ok": resp.status < 400, "status": resp.status, "csv_only": True}

    def verify(self) -> VerifyResult:
        return VerifyResult(ok=False, message=CSV_MESSAGE, warnings=[
            "Do NOT paste a Roqqu secret key anywhere: it is an unrestricted merchant key and CeeLedger "
            "has no use for it."])

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        raise UnsupportedError(CSV_MESSAGE)

    def sync(self, since: datetime, until: datetime, kinds: Optional[Iterable[Kind]] = None) -> SyncResult:
        res = SyncResult(source="roqqu", since=since, until=until)
        res.errors["all"] = CSV_MESSAGE
        return res


CONNECTOR = RoqquConnector
