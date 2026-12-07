"""Spenda (Spenda Africa Limited, https://spenda.africa) - CSV / statement import only.

Spenda is a Nigerian consumer "crypto spending" app (deposit supported crypto -> auto-converted to Naira;
pay bills, bank transfers, USD virtual card, stablecoin send). Research (Dec 2026) found NO public developer
API, API keys, or documented export endpoint for end users:

  * spenda.africa (home, /faq, /about-us, product pages) mentions no API, developer portal or API keys.
  * The App Store / Play listings describe an app only.
  * ``developer.bitspenda.app`` ("BitSpenda Payout API", ``X-API-Key`` header, business payout quotes) is a
    different, business payout-rail product on a different domain; no evidence links it to Spenda Africa and
    it exposes no end-user history, so it is deliberately NOT used here.
  * ``spenda.co`` / ``spenda-sa.com`` are unrelated companies (accounting software / a South African app).

Therefore this connector is ``csv_only``: ``ping`` and ``verify`` raise ``UnsupportedError``, ``fetch`` yields
nothing and raises ``UnsupportedError``, and the sync layer reports no events. See docs/sources/spenda.md for
the manual statement / bank-statement route. No network call is ever made by this class.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterator

from ..core.base import Connector
from ..core.errors import UnsupportedError
from ..core.models import Kind, LedgerEvent, SourceInfo, VerifyResult

_MSG = ("Spenda has no public user API (no API keys, no documented history endpoint). Import its data from an "
        "exported statement / your bank statement instead - see docs/sources/spenda.md.")


class SpendaConnector(Connector):
    info = SourceInfo(
        slug="spenda",
        name="Spenda (Nigeria) - CSV / statement import only",
        docs_url="https://spenda.africa/faq",
        auth_fields=(),
        required_permissions=(),
        supports=frozenset(),
        p2p="none",
        ip_whitelist="none",
        history_limits=("No API. Use the Naira bank payouts/deposits on your own bank statement, plus any "
                       "statement or receipts Spenda support provides. In-app statement export is unconfirmed."),
        region_notes="Nigeria-only consumer app; KYC is tied to a single account and Naira deposits must come from a same-name bank account.",
        status="csv_only",
        category="ramp",
    )
    default_base_url = ""

    def ping(self) -> dict:
        raise UnsupportedError(_MSG)

    def verify(self) -> VerifyResult:
        raise UnsupportedError(_MSG)

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        raise UnsupportedError(_MSG)


CONNECTOR = SpendaConnector
