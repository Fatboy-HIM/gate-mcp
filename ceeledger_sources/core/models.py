"""Normalised data model shared by every source connector.

Rules that every connector must follow:
  * Money and quantities are ``decimal.Decimal`` parsed from the exchange's STRING value.
    Never go through ``float``. Serialise as strings.
  * Timestamps are timezone-aware UTC ``datetime``.
  * ``external_id`` must be stable across syncs (order id, trade id, tx id). The sync layer
    de-duplicates on ``(source, kind, external_id)``.
  * Keep the exchange's original record in ``raw`` so nothing is lost.
  * ``dedupe_key`` is only unique within ONE connection. Trade ids are often per-symbol, and a
    user can connect two accounts at the same venue. The app that stores events must scope
    the key by its own connection id as well: (connection_id, source, kind, external_id).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Optional


class Kind(str, Enum):
    TRADE = "trade"                  # spot / margin fill on an order book
    P2P_ORDER = "p2p_order"          # peer-to-peer order (crypto <-> fiat)
    DEPOSIT = "deposit"              # crypto in from outside
    WITHDRAWAL = "withdrawal"        # crypto out to outside
    FIAT_DEPOSIT = "fiat_deposit"    # fiat in (bank transfer, card)
    FIAT_WITHDRAWAL = "fiat_withdrawal"
    CONVERT = "convert"              # instant swap / convert / quote-based trade
    REWARD = "reward"                # staking, earn, airdrop, referral
    TRANSFER = "transfer"            # internal move between own accounts at the same venue


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class LedgerEvent:
    source: str                       # connector slug, e.g. "binance"
    kind: Kind
    external_id: str
    ts: datetime                      # UTC
    account_id: str = "main"          # sub-account / wallet label
    side: Optional[Side] = None
    base_asset: Optional[str] = None  # asset bought/sold/moved, upper-case ("USDT")
    base_qty: Optional[Decimal] = None   # always positive; direction is in kind/side
    quote_asset: Optional[str] = None    # fiat or stable counter-asset ("NGN", "USDT")
    quote_qty: Optional[Decimal] = None  # always positive
    price: Optional[Decimal] = None      # quote per 1 base, as reported by the venue
    fee_asset: Optional[str] = None
    fee_qty: Optional[Decimal] = None
    status: str = "completed"         # completed | pending | failed | cancelled
    # P2P / fiat reconciliation helpers (feed the bank-matching engine)
    counterparty: Optional[str] = None       # counterparty nickname or real name if given
    payment_method: Optional[str] = None     # "Bank Transfer", "OPay", ...
    payment_reference: Optional[str] = None  # order number / narration the bank will show
    # On-chain helpers
    tx_hash: Optional[str] = None
    address: Optional[str] = None
    network: Optional[str] = None            # "TRC20", "ERC20", "BEP20", ...
    raw: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.ts.tzinfo is None:
            raise ValueError("LedgerEvent.ts must be timezone-aware (UTC)")
        self.ts = self.ts.astimezone(timezone.utc)

    @property
    def dedupe_key(self) -> tuple[str, str, str]:
        return (self.source, self.kind.value, self.external_id)

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        d: dict[str, Any] = {}
        for k, v in self.__dict__.items():
            if k == "raw" and not include_raw:
                continue
            if isinstance(v, Decimal):
                v = format(v, "f")
            elif isinstance(v, datetime):
                v = v.strftime("%Y-%m-%dT%H:%M:%SZ")
            elif isinstance(v, Enum):
                v = v.value
            d[k] = v
        return d


@dataclass(frozen=True)
class AuthField:
    name: str                 # key used in the credentials mapping, e.g. "api_key"
    label: str                # shown in the UI, e.g. "API key"
    secret: bool = False      # mask in UI, never log
    required: bool = True
    help: str = ""


@dataclass(frozen=True)
class SourceInfo:
    slug: str
    name: str
    docs_url: str                         # the official API docs page the connector was built from
    auth_fields: tuple[AuthField, ...]
    required_permissions: tuple[str, ...]  # what the user must tick, e.g. ("Read info",)
    supports: frozenset[Kind]
    p2p: str = "none"                     # "native" | "partial" | "none"
    ip_whitelist: str = "optional"        # "required" | "optional" | "none"
    history_limits: str = ""              # plain-language limits, e.g. "P2P: last 6 months only"
    region_notes: str = ""                # e.g. "Blocks US IPs"
    status: str = "unverified"            # "verified_live" | "fixture_tested" | "unverified" | "csv_only"
    category: str = "exchange"            # exchange | p2p | ramp | wallet | onchain


@dataclass
class VerifyResult:
    ok: bool
    account_label: str = ""
    permissions_found: list[str] = field(default_factory=list)
    risky_permissions: list[str] = field(default_factory=list)  # trade / withdraw rights etc.
    warnings: list[str] = field(default_factory=list)
    message: str = ""


@dataclass
class SyncResult:
    source: str
    events: list[LedgerEvent] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)      # kind -> message
    coverage: dict[str, dict[str, str]] = field(default_factory=dict)  # kind -> {first, last, note}
    since: Optional[datetime] = None
    until: Optional[datetime] = None
