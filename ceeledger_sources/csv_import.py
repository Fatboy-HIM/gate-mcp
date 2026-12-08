"""Generic, mapping-driven CSV importer: the fallback when a platform has no (usable) API.

Public surface
--------------
``import_csv(text_or_path, profile) -> list[LedgerEvent]``
    Parse a CSV export using a :class:`Profile` (column aliases -> LedgerEvent fields).
    Never drops a row silently: rows that cannot be parsed are collected in an
    :class:`ImportReport`.  By default (``strict=True``) any row error raises
    :class:`CsvImportError` (which carries the report); pass ``strict=False`` and a
    ``report=ImportReport()`` to get the good rows *and* the error list.
``detect_profile(header_row) -> Detection``  (unpackable as ``(profile, confidence)``)
``parse_amount`` / ``parse_decimal``  Decimal parsing for thousands separators, Naira sign etc.
``dedupe_against(events, existing_keys)``  skip events whose (source, kind, external_id) is known.
``find_overlaps(api_events, csv_events)``  report CSV rows already covered by API-synced events.

Design rules (see docs/sources/csv-import.md)
  * Money is Decimal, never float.  Timestamps are tz-aware UTC.
  * Ambiguous dates (01/02/2024 with nothing in the column that disambiguates) are FLAGGED
    as row errors, never guessed.  Pass ``day_first=True/False`` (or set it on the Profile) to resolve.
  * No exchange preset is shipped unless its column layout was confirmed on an official help
    page.  ``register_preset`` enforces a doc URL and a "confirmed on" date.  At the time of
    writing PRESETS is empty: the official Binance/Bybit/Gate/KuCoin/OKX/Busha/Breet pages
    describe *how* to export but do not publish the CSV column headers.
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable, Mapping, NamedTuple, Optional, Sequence, Union

from .core.models import Kind, LedgerEvent, Side

__all__ = [
    "Profile", "ImportReport", "RowError", "CsvImportError", "Detection", "Overlap", "OverlapReport",
    "GENERIC", "CEELEDGER_TEMPLATE", "PRESETS", "register_preset",
    "import_csv", "detect_profile", "parse_amount", "parse_decimal",
    "dedupe_against", "find_overlaps", "FIELDS",
]

# --------------------------------------------------------------------------------------------
# Field vocabulary
# --------------------------------------------------------------------------------------------
# Order matters: a header is consumed by the first field that claims it.
FIELDS: tuple[str, ...] = (
    "ts", "external_id", "kind", "side", "pair",
    "base_asset", "base_qty", "quote_asset", "quote_qty", "price",
    "fee_qty", "fee_asset", "status",
    "counterparty", "payment_method", "payment_reference",
    "tx_hash", "address", "network", "account_id",
)

_GENERIC_ALIASES: dict[str, tuple[str, ...]] = {
    "ts": ("timestamp", "date utc", "datetime", "date time", "created time", "create time", "created at",
           "execution time", "filled time", "order time", "transaction date", "transaction time",
           "completed at", "time", "date", "created"),
    "external_id": ("order id", "order number", "order no", "trade id", "transaction id", "txn id",
                    "execution id", "exec id", "fill id", "record id", "uuid", "id"),
    "kind": ("transaction type", "tx type", "kind", "operation", "activity", "category", "type"),
    "side": ("side", "trade side", "order side", "direction", "buy sell", "action"),
    "pair": ("trading pair", "currency pair", "spot pairs", "pair", "market", "symbol", "instrument"),
    "base_asset": ("base asset", "base currency", "crypto currency", "crypto", "asset type", "asset",
                   "coin", "token", "currency", "base"),
    "base_qty": ("filled quantity", "base amount", "crypto amount", "quantity", "qty", "executed",
                 "filled", "size", "volume", "amount"),
    "quote_asset": ("quote asset", "quote currency", "fiat currency", "fiat type", "fiat",
                    "counter currency", "quote"),
    "quote_qty": ("total price", "quote amount", "quote quantity", "fiat amount", "total amount",
                  "filled value", "notional", "proceeds", "turnover", "total", "value", "cost"),
    "price": ("unit price", "average price", "avg price", "executed price", "filled price",
              "exchange rate", "price", "rate"),
    "fee_qty": ("trading fee", "fee amount", "fee qty", "commission", "fees", "fee"),
    "fee_asset": ("fee asset", "fee currency", "fee coin", "commission asset"),
    "status": ("order status", "status", "state"),
    "counterparty": ("counterparty", "counter party", "merchant", "advertiser", "trader", "nickname"),
    "payment_method": ("payment method", "pay method", "payment channel", "payment", "bank"),
    "payment_reference": ("payment reference", "narration", "remark", "reference", "ref"),
    "tx_hash": ("transaction hash", "blockchain hash", "tx hash", "txid", "hash"),
    "address": ("wallet address", "destination address", "to address", "address", "destination"),
    "network": ("network", "chain", "protocol"),
    "account_id": ("sub account", "account", "wallet"),
}

# Words in a type/kind/side cell -> (Kind or None meaning "profile default", Side or None)
_KIND_WORDS: dict[str, tuple[Optional[Kind], Optional[Side]]] = {
    "buy": (None, Side.BUY), "bought": (None, Side.BUY), "purchase": (None, Side.BUY), "bid": (None, Side.BUY),
    "sell": (None, Side.SELL), "sold": (None, Side.SELL), "ask": (None, Side.SELL),
    "trade": (Kind.TRADE, None), "spot": (Kind.TRADE, None), "spot trade": (Kind.TRADE, None),
    "p2p": (Kind.P2P_ORDER, None), "p2p order": (Kind.P2P_ORDER, None), "c2c": (Kind.P2P_ORDER, None),
    "deposit": (Kind.DEPOSIT, None), "crypto deposit": (Kind.DEPOSIT, None), "receive": (Kind.DEPOSIT, None),
    "received": (Kind.DEPOSIT, None),
    "withdraw": (Kind.WITHDRAWAL, None), "withdrawal": (Kind.WITHDRAWAL, None),
    "crypto withdrawal": (Kind.WITHDRAWAL, None), "send": (Kind.WITHDRAWAL, None), "sent": (Kind.WITHDRAWAL, None),
    "fiat deposit": (Kind.FIAT_DEPOSIT, None), "ngn deposit": (Kind.FIAT_DEPOSIT, None),
    "naira deposit": (Kind.FIAT_DEPOSIT, None), "bank deposit": (Kind.FIAT_DEPOSIT, None),
    "fiat withdrawal": (Kind.FIAT_WITHDRAWAL, None), "ngn withdrawal": (Kind.FIAT_WITHDRAWAL, None),
    "naira withdrawal": (Kind.FIAT_WITHDRAWAL, None), "bank withdrawal": (Kind.FIAT_WITHDRAWAL, None),
    "convert": (Kind.CONVERT, None), "conversion": (Kind.CONVERT, None), "swap": (Kind.CONVERT, None),
    "reward": (Kind.REWARD, None), "staking": (Kind.REWARD, None), "staking reward": (Kind.REWARD, None),
    "interest": (Kind.REWARD, None), "airdrop": (Kind.REWARD, None), "bonus": (Kind.REWARD, None),
    "referral": (Kind.REWARD, None), "cashback": (Kind.REWARD, None), "earn": (Kind.REWARD, None),
    "transfer": (Kind.TRANSFER, None), "internal transfer": (Kind.TRANSFER, None),
}
_SIDE_WORDS = {w: s for w, (k, s) in _KIND_WORDS.items() if s is not None and k is None}
_SIDE_WORDS.update({"b": Side.BUY, "s": Side.SELL, "long": Side.BUY, "short": Side.SELL})

_STATUS_WORDS = {
    "completed": "completed", "complete": "completed", "finished": "completed", "success": "completed",
    "successful": "completed", "done": "completed", "filled": "completed", "confirmed": "completed",
    "released": "completed",
    "pending": "pending", "processing": "pending", "in progress": "pending", "open": "pending",
    "failed": "failed", "fail": "failed", "rejected": "failed", "expired": "failed", "error": "failed",
    "cancelled": "cancelled", "canceled": "cancelled", "cancel": "cancelled",
}

_KNOWN_QUOTES = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD", "DAI", "NGN", "USD", "EUR", "GBP", "BTC", "ETH", "BNB", "TRY")

_CURRENCY_SYMBOLS = {"₦": "NGN", "$": "USD", "€": "EUR", "£": "GBP"}
_NULLS = {"", "-", "--", "n/a", "na", "null", "none", "nan", "nil"}


# --------------------------------------------------------------------------------------------
# Errors / report
# --------------------------------------------------------------------------------------------
@dataclass
class RowError:
    line: int                 # 1-based line number in the file
    code: str                 # bad_decimal | bad_date | ambiguous_date | inconsistent_date_format | ...
    message: str
    field: str = ""
    raw: dict[str, str] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"line {self.line}: [{self.code}] {self.message}"


@dataclass
class ImportReport:
    profile: str = ""
    rows_read: int = 0              # data rows seen (excluding blanks)
    imported: int = 0
    blank_rows: int = 0
    errors: list[RowError] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    header_line: int = 1
    date_order: str = ""            # "iso_or_named" | "dmy" | "mdy" | "ambiguous" | "conflict" | "explicit_dmy" ...
    columns: dict[str, str] = field(default_factory=dict)       # field -> header used
    unmapped_headers: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        return (f"{self.profile}: {self.imported}/{self.rows_read} rows imported, "
                f"{len(self.errors)} errors, {len(self.warnings)} warnings")


class CsvImportError(Exception):
    """Raised for unusable files (no matching columns) and, in strict mode, for any row error."""

    def __init__(self, message: str, report: Optional[ImportReport] = None):
        super().__init__(message)
        self.report = report or ImportReport()


class _Row(Exception):
    def __init__(self, code: str, message: str, field_: str = ""):
        super().__init__(message)
        self.code, self.message, self.field = code, message, field_


# --------------------------------------------------------------------------------------------
# Profiles
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)
class Profile:
    name: str
    source: str                                   # LedgerEvent.source
    columns: Mapping[str, Sequence[str]]          # field -> header aliases (case-insensitive), priority order
    default_kind: Kind = Kind.TRADE
    date_formats: tuple[str, ...] = ()            # explicit strptime formats tried first
    day_first: Optional[bool] = None              # None: detect from the column, flag if ambiguous
    utc_offset_hours: float = 0.0                 # for naive timestamps (Nigeria/WAT = 1)
    decimal_comma: Optional[bool] = None          # None: heuristic; True: "1.234,5"; False: "1,234.5"
    defaults: Mapping[str, str] = field(default_factory=dict)   # quote_asset/base_asset/fee_asset/account_id/network
    required: tuple[str, ...] = ("ts",)
    confirmed_url: str = ""                       # official help page the layout was confirmed on
    confirmed_on: str = ""                        # ISO date
    notes: str = ""

    @property
    def is_preset(self) -> bool:
        return bool(self.confirmed_url and self.confirmed_on)

    @classmethod
    def from_mapping(cls, name: str, mapping: Mapping[str, str], *, source: str = "csv",
                     base: Optional["Profile"] = None, **kwargs: Any) -> "Profile":
        """Build a profile from a user's explicit {field: header} choice (UI column mapper).
        Unmapped fields still fall back to the aliases of ``base`` (default GENERIC)."""
        bad = [f for f in mapping if f not in FIELDS]
        if bad:
            raise ValueError(f"unknown fields: {bad}; valid: {list(FIELDS)}")
        base = base or GENERIC
        cols = {f: tuple(a) for f, a in base.columns.items()}
        for f, header in mapping.items():
            cols[f] = (header,)          # explicit choice replaces all aliases for that field
        return cls(name=name, source=source, columns=cols, **kwargs)


GENERIC = Profile(
    name="generic", source="csv", columns=_GENERIC_ALIASES,
    notes="Alias-based guess; verify the column mapping shown in ImportReport.columns.",
)

# Our own documented template (what the CeeLedger UI offers as a download).  Not a claim about any exchange.
CEELEDGER_TEMPLATE = Profile(
    name="ceeledger_template", source="csv",
    columns={
        "ts": ("date_utc",), "external_id": ("id",), "kind": ("type",), "side": ("side",),
        "base_asset": ("asset",), "base_qty": ("quantity",), "quote_asset": ("quote_asset",),
        "quote_qty": ("quote_quantity",), "price": ("price",), "fee_qty": ("fee",), "fee_asset": ("fee_asset",),
        "status": ("status",), "counterparty": ("counterparty",), "payment_method": ("payment_method",),
        "payment_reference": ("payment_reference",), "tx_hash": ("tx_hash",), "address": ("address",),
        "network": ("network",), "account_id": ("account",),
    },
    day_first=None,
    notes="CeeLedger's own CSV template: ISO-8601 UTC timestamps, dot decimals.",
)

PRESETS: dict[str, Profile] = {}


def register_preset(profile: Profile) -> Profile:
    """Add an exchange-specific preset.  Refuses presets without provenance."""
    if not (profile.confirmed_url.startswith("https://") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", profile.confirmed_on)):
        raise ValueError("a preset needs confirmed_url (official help page, https) and confirmed_on (YYYY-MM-DD)")
    PRESETS[profile.name] = profile
    return profile


# --------------------------------------------------------------------------------------------
# Header handling
# --------------------------------------------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.replace("﻿", "").lower()).strip()


_PAREN = re.compile(r"\(([^)]*)\)")
_ASSET_RE = re.compile(r"[A-Za-z0-9]{2,10}")


def _header_keys(h: str) -> tuple[str, str, Optional[str]]:
    """(full normalised, normalised with '(unit)' removed, unit-in-parentheses if it looks like an asset)."""
    full = _norm(h)
    m = _PAREN.search(h)
    stripped = _norm(_PAREN.sub(" ", h)) if m else full
    unit = None
    if m and _ASSET_RE.fullmatch(m.group(1).strip()):
        unit = m.group(1).strip().upper()
    return full, stripped, unit


def _resolve_columns(headers: Sequence[str], profile: Profile) -> tuple[dict[str, int], dict[str, Optional[str]]]:
    keys = [_header_keys(h) for h in headers]
    taken: set[int] = set()
    mapping: dict[str, int] = {}
    units: dict[str, Optional[str]] = {}
    for f in FIELDS:
        aliases = [_norm(a) for a in profile.columns.get(f, ())]
        for alias in aliases:
            hit = next((i for i, (full, stripped, _u) in enumerate(keys)
                        if i not in taken and (full == alias or stripped == alias)), None)
            if hit is not None:
                mapping[f], units[f] = hit, keys[hit][2]
                taken.add(hit)
                break
    return mapping, units


class Detection(NamedTuple):
    profile: Optional[Profile]
    confidence: float
    matched_fields: tuple[str, ...] = ()
    missing_required: tuple[str, ...] = ()


_CORE = ("ts", "side", "base_asset", "base_qty", "quote_qty", "price", "external_id", "pair", "kind")


def detect_profile(header_row: Sequence[str], candidates: Optional[Iterable[Profile]] = None) -> Detection:
    """Guess the profile for a header row.  Confidence in [0, 1]:

    0.55 * share of non-empty headers that map to a field
    0.45 * share of core fields (ts, side, asset, qty, quote, price, id, pair, kind) covered
    and x0.4 if a required field is missing.  Presets (confirmed layouts) win ties over GENERIC.
    Returns Detection(None, best_score) when nothing reaches 0.3.
    """
    headers = [h for h in header_row if h and h.strip()]
    if not headers:
        return Detection(None, 0.0)
    pool = list(candidates) if candidates is not None else [*PRESETS.values(), CEELEDGER_TEMPLATE, GENERIC]
    best: Optional[Detection] = None
    best_key: tuple = ()
    for prof in pool:
        mapping, _ = _resolve_columns(headers, prof)
        matched = tuple(f for f in FIELDS if f in mapping)
        missing = tuple(f for f in prof.required if f not in mapping)
        header_cov = len(mapping) / len(headers)
        core_cov = sum(1 for f in _CORE if f in mapping) / len(_CORE)
        conf = 0.55 * header_cov + 0.45 * core_cov
        if missing:
            conf *= 0.4
        conf = round(min(conf, 1.0), 3)
        key = (conf, prof.is_preset, prof is not GENERIC)
        if best is None or key > best_key:
            best, best_key = Detection(prof, conf, matched, missing), key
    if best is None or best.confidence < 0.3:
        return Detection(None, best.confidence if best else 0.0, best.matched_fields if best else ())
    return best


# --------------------------------------------------------------------------------------------
# Decimal parsing
# --------------------------------------------------------------------------------------------
_AMOUNT_RE = re.compile(
    r"^(?P<s1>[-+])?\s*(?P<pre>N|[A-Za-z]{2,10})?\s*(?P<s2>[-+])?\s*"
    r"(?P<num>(?:\d|\.\d)[\d.,' ]*?(?:[eE][-+]?\d+)?)\s*(?P<suf>[A-Za-z][A-Za-z0-9]{1,9})?$"
)


def _normalise_number(num: str, decimal_comma: Optional[bool]) -> str:
    num = num.replace(" ", "").replace("'", "")
    exp = ""
    m = re.search(r"[eE][-+]?\d+$", num)
    if m:
        num, exp = num[:m.start()], m.group(0)
    has_c, has_d = "," in num, "." in num
    if decimal_comma is True:
        if has_c and num.count(",") > 1:
            raise ValueError("more than one decimal comma")
        num = num.replace(".", "").replace(",", ".")
    elif decimal_comma is False:
        num = num.replace(",", "")
    elif has_c and has_d:
        dec = "," if num.rfind(",") > num.rfind(".") else "."
        thou = "." if dec == "," else ","
        if num.count(dec) > 1:
            raise ValueError("ambiguous separators")
        num = num.replace(thou, "").replace(dec, ".")
    elif has_c:
        parts = num.split(",")
        if len(parts) == 2 and not (len(parts[1]) == 3 and parts[0] not in ("0", "") and len(parts[0]) <= 3):
            num = parts[0] + "." + parts[1]                        # "1,5" "0,500" "12,3456" -> decimal comma
        else:
            if any(len(p) != 3 for p in parts[1:]) or not (1 <= len(parts[0]) <= 3):
                raise ValueError("misplaced thousands separator")
            num = "".join(parts)
    elif has_d and num.count(".") > 1:
        parts = num.split(".")
        if any(len(p) != 3 for p in parts[1:]) or not (1 <= len(parts[0]) <= 3):
            raise ValueError("misplaced thousands separator")
        num = "".join(parts)
    return num + exp


def parse_amount(text: Optional[str], decimal_comma: Optional[bool] = None) -> tuple[Optional[Decimal], Optional[str]]:
    """Parse '₦1,234,567.89', 'NGN 1 234,50', '(1,000)', '0.5 BTC', '1E-8' -> (Decimal, unit or None).
    Empty / '-' / 'N/A' -> (None, None).  Raises ValueError on anything it cannot parse unambiguously."""
    if text is None:
        return None, None
    s = text.replace(" ", " ").replace(" ", " ").strip()
    if s.lower() in _NULLS:
        return None, None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1].strip()
    unit: Optional[str] = None
    for sym, code in _CURRENCY_SYMBOLS.items():
        if sym in s:
            unit, s = code, s.replace(sym, "").strip()
    m = _AMOUNT_RE.match(s)
    if not m:
        raise ValueError(f"not a number: {text!r}")
    if m.group("s1") == "-" or m.group("s2") == "-":
        neg = not neg if neg else True
    pre, suf = m.group("pre"), m.group("suf")
    if pre:
        unit = "NGN" if pre == "N" else pre.upper()
    if suf:
        unit = suf.upper()
    try:
        value = Decimal(_normalise_number(m.group("num"), decimal_comma))
    except InvalidOperation as e:
        raise ValueError(f"not a number: {text!r}") from e
    if not value.is_finite():
        raise ValueError(f"not a finite number: {text!r}")
    return (-value if neg else value), unit


def parse_decimal(text: Optional[str], decimal_comma: Optional[bool] = None) -> Optional[Decimal]:
    return parse_amount(text, decimal_comma)[0]


# --------------------------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------------------------
_TZ = r"(?P<tz>Z|UTC|GMT|[+-]\d{2}:?\d{2})?"
_ISO_RE = re.compile(
    r"^(?P<y>\d{4})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})"
    r"(?:[T ,]+(?P<H>\d{1,2}):(?P<M>\d{2})(?::(?P<S>\d{2})(?:[.,](?P<f>\d{1,9}))?)?\s*(?P<ap>AM|PM)?)?\s*" + _TZ + "$", re.I)
_SLASH_RE = re.compile(
    r"^(?P<a>\d{1,2})[/.\-](?P<b>\d{1,2})[/.\-](?P<y>\d{4})"
    r"(?:[T ,]+(?P<H>\d{1,2}):(?P<M>\d{2})(?::(?P<S>\d{2})(?:[.,](?P<f>\d{1,9}))?)?\s*(?P<ap>AM|PM)?)?\s*" + _TZ + "$", re.I)
_EPOCH_RE = re.compile(r"^(?P<n>\d{10}|\d{13})(?:\.(?P<f>\d+))?$")
_NAMED_FORMATS = (
    "%d %b %Y %H:%M:%S", "%d %b %Y %H:%M", "%d %b %Y", "%d %B %Y %H:%M:%S", "%d %B %Y %H:%M", "%d %B %Y",
    "%b %d, %Y %H:%M:%S", "%b %d, %Y %I:%M %p", "%b %d, %Y", "%B %d, %Y %H:%M:%S", "%B %d, %Y",
    "%d-%b-%Y %H:%M:%S", "%d-%b-%Y",
)


def _tz_of(tz: Optional[str]) -> Optional[timezone]:
    if not tz:
        return None
    if tz.upper() in ("Z", "UTC", "GMT"):
        return timezone.utc
    sign = 1 if tz[0] == "+" else -1
    digits = tz[1:].replace(":", "")
    return timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:])))


def _build(y: int, mo: int, d: int, m: re.Match, naive_offset: float) -> datetime:
    hh = int(m.group("H") or 0)
    ap = (m.group("ap") or "").upper()
    if ap:
        if not 1 <= hh <= 12:
            raise _Row("bad_date", "hour out of range for AM/PM")
        hh = hh % 12 + (12 if ap == "PM" else 0)
    frac = (m.group("f") or "0")[:6].ljust(6, "0")
    try:
        dt = datetime(y, mo, d, hh, int(m.group("M") or 0), int(m.group("S") or 0), int(frac))
    except ValueError as e:
        raise _Row("bad_date", str(e))
    tz = _tz_of(m.group("tz"))
    if tz is None:
        return (dt - timedelta(hours=naive_offset)).replace(tzinfo=timezone.utc)
    return dt.replace(tzinfo=tz).astimezone(timezone.utc)


def _scan_date_order(values: Iterable[str]) -> str:
    """Look at every slash-style date in the column: 'dmy' / 'mdy' if some value proves it,
    'ambiguous' if all are compatible with both, 'conflict' if values prove both, '' if none are slash-style."""
    saw = dmy = mdy = False
    for v in values:
        m = _SLASH_RE.match(v.strip())
        if not m:
            continue
        saw = True
        a, b = int(m.group("a")), int(m.group("b"))
        if a > 12 and b <= 12:
            dmy = True
        elif b > 12 and a <= 12:
            mdy = True
        elif a > 12 and b > 12:
            dmy = mdy = True
    if not saw:
        return ""
    if dmy and mdy:
        return "conflict"
    return "dmy" if dmy else "mdy" if mdy else "ambiguous"


def _parse_ts(raw: str, order: str, profile: Profile) -> datetime:
    s = raw.strip()
    if not s:
        raise _Row("missing_value", "empty timestamp", "ts")
    off = profile.utc_offset_hours
    for fmt in profile.date_formats:
        try:
            return (datetime.strptime(s, fmt) - timedelta(hours=off)).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    m = _EPOCH_RE.match(s)
    if m:
        n = int(m.group("n"))
        secs = n / 1000 if len(m.group("n")) == 13 else n
        return datetime.fromtimestamp(secs, tz=timezone.utc)
    m = _ISO_RE.match(s)
    if m:
        return _build(int(m.group("y")), int(m.group("m")), int(m.group("d")), m, off)
    m = _SLASH_RE.match(s)
    if m:
        a, b, y = int(m.group("a")), int(m.group("b")), int(m.group("y"))
        if order == "conflict":
            raise _Row("inconsistent_date_format",
                       "this column mixes DD/MM/YYYY and MM/DD/YYYY values; split the file or fix the export", "ts")
        if a == b:
            return _build(y, b, a, m, off)                   # same either way
        if a > 12 and b <= 12:
            return _build(y, b, a, m, off)                   # unambiguous by value
        if b > 12 and a <= 12:
            return _build(y, a, b, m, off)
        if order in ("dmy", "explicit_dmy"):
            return _build(y, b, a, m, off)
        if order in ("mdy", "explicit_mdy"):
            return _build(y, a, b, m, off)
        raise _Row("ambiguous_date",
                   f"{s!r} could be DD/MM or MM/DD and nothing in this column settles it; "
                   "pass day_first=True (DD/MM/YYYY) or day_first=False (MM/DD/YYYY)", "ts")
    for fmt in _NAMED_FORMATS:
        try:
            return (datetime.strptime(s, fmt) - timedelta(hours=off)).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise _Row("bad_date", f"unrecognised date {raw!r}", "ts")


# --------------------------------------------------------------------------------------------
# File reading
# --------------------------------------------------------------------------------------------
def _read_text(src: Union[str, bytes, os.PathLike]) -> str:
    if isinstance(src, bytes):
        return src.decode("utf-8-sig")
    if isinstance(src, os.PathLike) or (isinstance(src, str) and "\n" not in src and "\r" not in src
                                        and len(src) < 1024 and os.path.isfile(src)):
        return Path(src).read_text(encoding="utf-8-sig")
    return src.lstrip("﻿")


def _sniff_delimiter(text: str) -> str:
    sample = [ln for ln in text.splitlines()[:10] if ln.strip()]
    best, best_score = ",", (0, 0)
    for d in (",", ";", "\t", "|"):
        rows = list(csv.reader(sample, delimiter=d))
        widths = [len(r) for r in rows]
        if not widths or max(widths) < 2:
            continue
        common = max(set(widths), key=widths.count)
        score = (widths.count(common), common)
        if common > 1 and score > best_score:
            best, best_score = d, score
    return best


def _locate_header(rows: list[tuple[int, list[str]]], profile: Profile) -> int:
    """Index into rows of the header: first of the top 10 rows mapping the most fields (ties -> earliest)."""
    best_i, best_n = 0, -1
    for i, (_, cells) in enumerate(rows[:10]):
        n = len(_resolve_columns([c for c in cells], profile)[0])
        if n > best_n:
            best_i, best_n = i, n
    return best_i


# --------------------------------------------------------------------------------------------
# Row -> event
# --------------------------------------------------------------------------------------------
def _cell(row: Sequence[str], mapping: Mapping[str, int], f: str) -> str:
    i = mapping.get(f)
    return row[i].strip() if i is not None and i < len(row) else ""


def _split_pair(pair: str) -> tuple[Optional[str], Optional[str]]:
    p = pair.strip().upper()
    m = re.fullmatch(r"([A-Z0-9]{2,10})\s*[/\-_:]\s*([A-Z0-9]{2,10})", p)
    if m:
        return m.group(1), m.group(2)
    for q in sorted(_KNOWN_QUOTES, key=len, reverse=True):
        if p.endswith(q) and len(p) > len(q):
            return p[:-len(q)], q
    return None, None


def _row_to_event(row: Sequence[str], headers: Sequence[str], mapping: dict[str, int],
                  units: dict[str, Optional[str]], profile: Profile, order: str) -> LedgerEvent:
    dc = profile.decimal_comma
    get = lambda f: _cell(row, mapping, f)  # noqa: E731
    dflt = profile.defaults

    ts = _parse_ts(get("ts"), order, profile)

    # kind + side ------------------------------------------------------------------------
    kind, side = profile.default_kind, None
    if "kind" in mapping and get("kind"):
        word = _norm(get("kind"))
        if word not in _KIND_WORDS:
            raise _Row("unknown_type", f"unrecognised transaction type {get('kind')!r}", "kind")
        k, s = _KIND_WORDS[word]
        kind, side = (k or profile.default_kind), s
    if "side" in mapping and get("side"):
        w = _norm(get("side"))
        if w not in _SIDE_WORDS:
            raise _Row("unknown_side", f"unrecognised side {get('side')!r} (expected buy/sell)", "side")
        side = _SIDE_WORDS[w]

    # amounts ----------------------------------------------------------------------------
    def amt(f: str) -> tuple[Optional[Decimal], Optional[str]]:
        try:
            v, u = parse_amount(get(f), dc)
        except ValueError as e:
            raise _Row("bad_decimal", f"{f}: {e}", f)
        return v, u or units.get(f)

    base_qty, base_u = amt("base_qty") if "base_qty" in mapping else (None, None)
    quote_qty, quote_u = amt("quote_qty") if "quote_qty" in mapping else (None, None)
    price, price_u = amt("price") if "price" in mapping else (None, None)
    fee_qty, fee_u = amt("fee_qty") if "fee_qty" in mapping else (None, None)

    base_asset = (get("base_asset") or base_u or dflt.get("base_asset") or "").upper() or None
    quote_asset = (get("quote_asset") or quote_u or price_u or dflt.get("quote_asset") or "").upper() or None
    if "pair" in mapping and get("pair"):
        pb, pq = _split_pair(get("pair"))
        if pb is None:
            raise _Row("bad_pair", f"cannot split trading pair {get('pair')!r}", "pair")
        base_asset, quote_asset = base_asset or pb, quote_asset or pq
    fee_asset = (get("fee_asset") or fee_u or dflt.get("fee_asset") or "").upper() or None
    if fee_qty is not None and fee_qty < 0:
        fee_qty = -fee_qty

    if base_qty is not None and base_qty < 0:
        if side is None and kind in (Kind.TRADE, Kind.P2P_ORDER, Kind.CONVERT):
            side = Side.SELL                               # signed-quantity exports: negative = disposal
        base_qty = -base_qty
    if quote_qty is not None:
        quote_qty = abs(quote_qty)
    if price is not None:
        price = abs(price)

    if base_qty is None or not base_asset:
        raise _Row("missing_value", "quantity and asset are required", "base_qty" if base_qty is None else "base_asset")
    if base_qty == 0:
        raise _Row("zero_qty", "quantity is zero", "base_qty")
    if kind in (Kind.TRADE, Kind.P2P_ORDER) and side is None:
        raise _Row("cannot_infer_side", "no buy/sell indicator (map a side/type column or use signed quantities)", "side")

    if base_qty and price is not None and quote_qty is None:
        quote_qty = base_qty * price
    elif base_qty and quote_qty is not None and price is None:
        price = quote_qty / base_qty

    status = "completed"
    if "status" in mapping and get("status"):
        w = _norm(get("status"))
        if w not in _STATUS_WORDS:
            raise _Row("unknown_status", f"unrecognised status {get('status')!r}", "status")
        status = _STATUS_WORDS[w]

    raw = {h: (row[i] if i < len(row) else "") for i, h in enumerate(headers)}
    return LedgerEvent(
        source=profile.source, kind=kind, external_id=get("external_id"), ts=ts,
        account_id=get("account_id") or dflt.get("account_id", "main"),
        side=side, base_asset=base_asset, base_qty=base_qty, quote_asset=quote_asset, quote_qty=quote_qty,
        price=price, fee_asset=fee_asset, fee_qty=fee_qty, status=status,
        counterparty=get("counterparty") or None, payment_method=get("payment_method") or None,
        payment_reference=get("payment_reference") or None, tx_hash=get("tx_hash") or None,
        address=get("address") or None, network=(get("network") or dflt.get("network") or None),
        raw=raw,
    )


def _synth_id(ev: LedgerEvent) -> str:
    parts = [ev.source, ev.kind.value, ev.ts.isoformat(), ev.base_asset or "", format(ev.base_qty or 0, "f"),
             ev.quote_asset or "", format(ev.quote_qty, "f") if ev.quote_qty is not None else "",
             ev.side.value if ev.side else ""]
    return "csv-" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------------------------
# import_csv
# --------------------------------------------------------------------------------------------
def import_csv(text_or_path: Union[str, bytes, os.PathLike], profile: Profile = GENERIC, *,
               report: Optional[ImportReport] = None, strict: bool = True,
               day_first: Optional[bool] = None, delimiter: Optional[str] = None) -> list[LedgerEvent]:
    """Parse ``text_or_path`` with ``profile``.  See module docstring for error semantics.

    ``day_first`` overrides ``profile.day_first`` for slash-style dates.
    Raises CsvImportError if the header cannot satisfy ``profile.required``; in strict mode also if any row failed.
    """
    rep = report if report is not None else ImportReport()
    rep.profile = profile.name
    text = _read_text(text_or_path)
    delim = delimiter or _sniff_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim)
    rows: list[tuple[int, list[str]]] = []
    for r in reader:
        rows.append((reader.line_num, r))
    nonblank = [(ln, r) for ln, r in rows if any(c.strip() for c in r)]
    if not nonblank:
        raise CsvImportError("file is empty", rep)

    hi = _locate_header(nonblank, profile)
    header_line, header_cells = nonblank[hi]
    headers = [h.strip().lstrip("﻿") for h in header_cells]
    mapping, units = _resolve_columns(headers, profile)
    rep.header_line = header_line
    rep.columns = {f: headers[i] for f, i in mapping.items()}
    mapped = set(mapping.values())
    rep.unmapped_headers = [h for i, h in enumerate(headers) if i not in mapped and h]
    missing = [f for f in profile.required if f not in mapping]
    if "base_qty" not in mapping and "quote_qty" not in mapping:
        missing.append("base_qty")
    if missing:
        raise CsvImportError(
            f"profile {profile.name!r} could not find columns for {missing}; headers seen: {headers}. "
            "Use Profile.from_mapping() to map columns explicitly.", rep)
    if len(set(_norm(h) for h in headers if h)) < len([h for h in headers if h]):
        rep.warnings.append("duplicate header names; the first matching column was used")

    data = nonblank[hi + 1:]
    rep.blank_rows = len(rows) - len(nonblank)
    eff_day_first = day_first if day_first is not None else profile.day_first
    if eff_day_first is not None:
        order = "explicit_dmy" if eff_day_first else "explicit_mdy"
    else:
        order = _scan_date_order(_cell(r, mapping, "ts") for _, r in data)
    rep.date_order = order or "iso_or_named"
    if order == "ambiguous":
        rep.warnings.append("dates look like DD/MM/YYYY or MM/DD/YYYY and nothing disambiguates them: "
                            "ambiguous rows were NOT guessed; pass day_first=True/False")
    if order == "conflict":
        rep.warnings.append("date column mixes DD/MM/YYYY and MM/DD/YYYY values")

    events: list[LedgerEvent] = []
    seen_ids: dict[str, int] = {}
    synth_count: dict[str, int] = {}
    for line, cells in data:
        rep.rows_read += 1
        raw = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(headers)}
        if len(cells) < len(headers) - 0 and not all(not c.strip() for c in cells[len(cells):]):
            pass
        if len(cells) < len([h for h in headers if h]) and len(cells) <= max(mapping.values()):
            rep.errors.append(RowError(line, "bad_row_width", f"row has {len(cells)} cells, header has {len(headers)}", "", raw))
            continue
        try:
            ev = _row_to_event(cells, headers, mapping, units, profile, order)
        except _Row as e:
            rep.errors.append(RowError(line, e.code, e.message, e.field, raw))
            continue
        if ev.external_id:
            n = seen_ids.get(ev.external_id, 0) + 1
            seen_ids[ev.external_id] = n
            if n > 1:
                rep.warnings.append(f"line {line}: external id {ev.external_id!r} repeated in file; "
                                    f"kept as '{ev.external_id}:{n}' so no row is lost")
                ev.external_id = f"{ev.external_id}:{n}"
        else:
            base = _synth_id(ev)
            synth_count[base] = synth_count.get(base, 0) + 1
            ev.external_id = base if synth_count[base] == 1 else f"{base}:{synth_count[base]}"
        events.append(ev)
    rep.imported = len(events)
    if "external_id" not in mapping and events:
        rep.warnings.append("no id column: ids are synthesised from time/asset/amount and are only stable "
                            "if the exported values do not change")
    if strict and rep.errors:
        raise CsvImportError(f"{len(rep.errors)} of {rep.rows_read} rows failed (first: {rep.errors[0]})", rep)
    return events


# --------------------------------------------------------------------------------------------
# Dedupe against known keys
# --------------------------------------------------------------------------------------------
def dedupe_against(events: Iterable[LedgerEvent],
                   existing: Iterable[Union[tuple, LedgerEvent]] = ()) -> tuple[list[LedgerEvent], list[LedgerEvent]]:
    """Split ``events`` into (new, duplicates) using the sync layer's key (source, kind, external_id).
    ``existing`` may hold keys or LedgerEvents.  Duplicates inside ``events`` itself are also reported."""
    known = {e.dedupe_key if isinstance(e, LedgerEvent) else tuple(e) for e in existing}
    new: list[LedgerEvent] = []
    dups: list[LedgerEvent] = []
    for ev in events:
        if ev.dedupe_key in known:
            dups.append(ev)
        else:
            known.add(ev.dedupe_key)
            new.append(ev)
    return new, dups


# --------------------------------------------------------------------------------------------
# Overlap with API-synced events
# --------------------------------------------------------------------------------------------
@dataclass
class Overlap:
    csv_event: LedgerEvent
    api_event: LedgerEvent
    reason: str                   # "same_id" | "same_asset_qty_time"
    seconds_apart: float


@dataclass
class OverlapReport:
    covered: list[Overlap] = field(default_factory=list)
    uncovered: list[LedgerEvent] = field(default_factory=list)
    before_api_history: list[LedgerEvent] = field(default_factory=list)   # uncovered rows older than the first API event
    api_first: Optional[datetime] = None
    api_last: Optional[datetime] = None

    @property
    def covered_events(self) -> list[LedgerEvent]:
        return [o.csv_event for o in self.covered]

    def summary(self) -> str:
        return (f"{len(self.covered)} CSV rows already covered by API data, {len(self.uncovered)} new "
                f"({len(self.before_api_history)} older than the API's first record)")


def _direction(ev: LedgerEvent) -> Optional[int]:
    if ev.kind in (Kind.DEPOSIT, Kind.FIAT_DEPOSIT, Kind.REWARD):
        return 1
    if ev.kind in (Kind.WITHDRAWAL, Kind.FIAT_WITHDRAWAL):
        return -1
    if ev.side is Side.BUY:
        return 1
    if ev.side is Side.SELL:
        return -1
    return None


def find_overlaps(api_events: Iterable[LedgerEvent], csv_events: Iterable[LedgerEvent], *,
                  window: timedelta = timedelta(minutes=2), compare_source: bool = False) -> OverlapReport:
    """Report which CSV events are already represented in ``api_events`` (so they must not be counted twice).

    A CSV row is covered when an API event has
      (a) the same external_id (and same source if ``compare_source``), or
      (b) the same base asset and exactly the same base quantity, compatible direction
          (buy/deposit vs sell/withdrawal; unknown direction is compatible), within ``window`` (default 2 minutes).
    Each API event covers at most ONE csv row (nearest in time wins), so two genuine identical trades inside
    the window are not both swallowed by a single API record.  ``compare_source`` defaults to False because a
    generic CSV profile's source ('csv') differs from the connector slug.
    """
    api = list(api_events)
    rep = OverlapReport()
    if api:
        rep.api_first = min(e.ts for e in api)
        rep.api_last = max(e.ts for e in api)
    by_id: dict[str, list[int]] = {}
    by_asset: dict[Optional[str], list[tuple[datetime, int]]] = {}
    for i, e in enumerate(api):
        if e.external_id:
            by_id.setdefault(e.external_id, []).append(i)
        by_asset.setdefault(e.base_asset, []).append((e.ts, i))
    for lst in by_asset.values():
        lst.sort()
    used: set[int] = set()

    for ev in sorted(csv_events, key=lambda e: e.ts):
        hit: Optional[tuple[int, str, float]] = None
        for i in by_id.get(ev.external_id, ()):
            if i in used or (compare_source and api[i].source != ev.source):
                continue
            hit = (i, "same_id", abs((api[i].ts - ev.ts).total_seconds()))
            break
        if hit is None and ev.base_qty is not None:
            lst = by_asset.get(ev.base_asset, [])
            keys = [t for t, _ in lst]
            lo, hi = bisect_left(keys, ev.ts - window), bisect_right(keys, ev.ts + window)
            best: Optional[tuple[float, int]] = None
            for _, i in lst[lo:hi]:
                a = api[i]
                if i in used or a.base_qty != ev.base_qty:
                    continue
                if compare_source and a.source != ev.source:
                    continue
                da, dc = _direction(a), _direction(ev)
                if da is not None and dc is not None and da != dc:
                    continue
                d = abs((a.ts - ev.ts).total_seconds())
                if best is None or d < best[0]:
                    best = (d, i)
            if best:
                hit = (best[1], "same_asset_qty_time", best[0])
        if hit:
            used.add(hit[0])
            rep.covered.append(Overlap(ev, api[hit[0]], hit[1], hit[2]))
        else:
            rep.uncovered.append(ev)
            if rep.api_first is not None and ev.ts < rep.api_first:
                rep.before_api_history.append(ev)
    return rep
