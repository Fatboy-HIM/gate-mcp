"""Tron on-chain connector (TRX + TRC20 transfers) read through TronGrid.

Only a PUBLIC wallet address is needed. No signing, no sending, no secrets. An optional TronGrid
API key (``TRON-PRO-API-KEY`` header) lifts the anonymous rate limit.

Docs this connector was built from (read 2026-12):
  * GET /v1/accounts/{address}/transactions/trc20   (TRC20 Transfer / Approval records)
    https://developers.tron.network/reference/get-trc20-transaction-info-by-account-address
  * GET /v1/accounts/{address}/transactions          (TRX transfers, contract calls, ...)
    https://developers.tron.network/reference/get-transaction-info-by-account-address
  * Rate limits: https://developers.tron.network/reference/rate-limits

Import rule (documented, configurable):
  * Zero-value transfers are always dropped (address-poisoning tricks use them).
  * TRC20 tokens: only contracts on the allow-list are imported (USDT-TRC20 by default; add more with
    ``extra_tokens``; ``include_all_tokens=true`` turns the allow-list off). The CONTRACT address is
    matched, never the symbol, because spam tokens copy the "USDT" symbol.
  * INCOMING transfers smaller than ``dust_min`` (default 0.01 of the asset) are dropped as dust.
    Outgoing transfers and own-wallet moves are never dropped for being small.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, SourceError
from ..core.http import HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, SourceInfo, VerifyResult
from ..core.signing import from_ms, to_ms

USDT_TRC20 = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"

#: contract -> canonical symbol. Deliberately tiny; extend with the ``extra_tokens`` credential.
DEFAULT_TOKENS: dict[str, str] = {USDT_TRC20: "USDT"}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_MAX_PAGES = 1000          # hard stop so a misbehaving server can never loop forever


# --- address helpers ---------------------------------------------------------------------------
def _b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        i = _B58.find(ch)
        if i < 0:
            raise ValueError("not base58")
        n = n * 58 + i
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def _b58encode(b: bytes) -> str:
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(b) - len(b.lstrip(b"\x00"))) + out


def _checksum(payload: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]


def is_valid_tron_address(addr: str) -> bool:
    """Base58Check, 25 bytes, version byte 0x41 (all mainnet addresses start with ``T``)."""
    try:
        raw = _b58decode(addr)
    except ValueError:
        return False
    return len(raw) == 25 and raw[0] == 0x41 and _checksum(raw[:21]) == raw[21:]


def hex_to_tron(hex_addr: str) -> str:
    """TronGrid raw_data uses 21-byte hex (``41...``). Convert to the Base58 form users know."""
    h = hex_addr.lower()
    if h.startswith("0x"):
        h = "41" + h[2:]
    payload = bytes.fromhex(h)
    return _b58encode(payload + _checksum(payload))


def _split(value: str) -> list[str]:
    return [p.strip() for p in (value or "").replace(";", ",").replace("\n", ",").split(",") if p.strip()]


def _flag(value: Optional[str]) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "on")


def _scale(raw: str | int, decimals: int) -> Decimal:
    """Exact integer-string -> Decimal scaling (no float, no context rounding)."""
    return Decimal(f"{int(raw)}E-{int(decimals)}")


# --- connector ---------------------------------------------------------------------------------
class TronConnector(Connector):
    default_base_url = "https://api.trongrid.io"

    info = SourceInfo(
        slug="tron",
        name="Tron wallet (TRX + TRC20, e.g. USDT-TRC20)",
        docs_url="https://developers.tron.network/reference/trongrid-v1-api-overview",
        auth_fields=(
            AuthField("address", "Tron wallet address(es)", secret=False,
                      help="Public address starting with T. Several addresses: separate with commas; "
                           "transfers between them are tagged as own-wallet TRANSFERs."),
            AuthField("api_key", "TronGrid API key (optional)", secret=True, required=False,
                      help="Free key from trongrid.io. Without it TronGrid rate-limits hard."),
            AuthField("extra_tokens", "Extra TRC20 contracts to import (optional)", secret=False, required=False,
                      help="Comma-separated TRC20 contract addresses added to the allow-list."),
            AuthField("include_all_tokens", "Import every TRC20 token (optional)", secret=False, required=False,
                      help="true = turn the allow-list off (spam/airdrop tokens will appear)."),
            AuthField("dust_min", "Ignore incoming transfers below (optional)", secret=False, required=False,
                      help="Default 0.01 (of the asset). Zero-value transfers are always ignored."),
        ),
        required_permissions=(),
        supports=frozenset({Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.TRANSFER}),
        p2p="none",
        ip_whitelist="none",
        history_limits="Confirmed transactions only. TRC20 allow-list (USDT by default) plus TRX. "
                       "TRC10, internal transactions, staking rewards and TRX burned as fees on "
                       "TRC20 sends are not imported.",
        region_notes="TronGrid is reachable from Nigeria; anonymous use is heavily rate-limited.",
        status="fixture_tested",
        category="onchain",
    )

    # ---- configuration --------------------------------------------------------------------
    @property
    def addresses(self) -> list[str]:
        seen: dict[str, None] = {}
        for a in _split(self.credentials.get("address", "")):
            seen.setdefault(a, None)
        return list(seen)

    @property
    def allow_list(self) -> dict[str, str]:
        tokens = dict(DEFAULT_TOKENS)
        for c in _split(self.credentials.get("extra_tokens", "")):
            tokens.setdefault(c, "")          # symbol comes from the API for user-added contracts
        return tokens

    @property
    def include_all(self) -> bool:
        return _flag(self.credentials.get("include_all_tokens"))

    @property
    def dust_min(self) -> Decimal:
        raw = (self.credentials.get("dust_min") or "").strip()
        if not raw:
            return Decimal("0.01")
        try:
            return Decimal(raw)
        except InvalidOperation:
            raise SourceError(f"dust_min must be a number, got {raw!r}")

    # ---- http -----------------------------------------------------------------------------
    def _get(self, path: str, params: list[tuple[str, str]]) -> dict:
        headers = {"Accept": "application/json"}
        if self.credentials.get("api_key"):
            headers["TRON-PRO-API-KEY"] = self.credentials["api_key"]
        req = HttpRequest("GET", f"{self.base_url}{path}", urlencode(params, safe=","), headers)
        try:
            resp = self.http.send(req)
        except AuthError as e:
            raise AuthError(f"{e} (TronGrid answers 403 when an address/IP is blocked or rate limited; "
                            f"add a free TronGrid API key and retry later)") from None
        try:
            body = resp.json()
        except ValueError:
            raise ApiError(resp.status, None, f"non-JSON answer: {resp.text[:200]}")
        if resp.status != 200 or not isinstance(body, dict) or body.get("success") is False:
            msg = (body or {}).get("error") if isinstance(body, dict) else resp.text[:200]
            raise ApiError(resp.status, (body or {}).get("statusCode") if isinstance(body, dict) else None,
                           str(msg))
        return body

    def _paged(self, path: str, params: list[tuple[str, str]]) -> Iterator[dict]:
        """Follow ``meta.fingerprint``; all other parameters stay identical (documented requirement)."""
        fingerprint = None
        for _ in range(_MAX_PAGES):
            q = list(params) + ([("fingerprint", fingerprint)] if fingerprint else [])
            body = self._get(path, q)
            for rec in body.get("data") or []:
                yield rec
            fingerprint = (body.get("meta") or {}).get("fingerprint")
            if not fingerprint:
                return
        raise SourceError("TronGrid paging did not terminate; aborting")

    # ---- contract methods -----------------------------------------------------------------
    def ping(self) -> dict:
        probe = self.addresses[0] if self.addresses else USDT_TRC20
        body = self._get(f"/v1/accounts/{probe}/transactions", [("limit", "1"), ("only_confirmed", "true")])
        return {"ok": bool(body.get("success", True)), "endpoint": self.base_url}

    def verify(self) -> VerifyResult:
        addrs = self.addresses
        if not addrs:
            return VerifyResult(False, message="Enter at least one Tron address (starts with T).")
        bad = [a for a in addrs if not is_valid_tron_address(a)]
        if bad:
            return VerifyResult(False, message=f"Not a valid Tron address: {', '.join(bad)}. "
                                               f"It must start with T and be 34 characters.")
        warnings: list[str] = []
        try:
            self._get(f"/v1/accounts/{addrs[0]}/transactions/trc20", [("limit", "1"), ("only_confirmed", "true")])
        except SourceError as e:
            return VerifyResult(False, account_label=_label(addrs), message=f"TronGrid check failed: {e}")
        if not self.credentials.get("api_key"):
            warnings.append("No TronGrid API key: expect rate limiting on large histories.")
        if self.include_all:
            warnings.append("All TRC20 tokens are imported; spam/airdrop tokens may appear.")
        return VerifyResult(True, account_label=_label(addrs),
                            permissions_found=["public address (read-only)"], risky_permissions=[],
                            warnings=warnings, message="Address format is valid and TronGrid answered.")

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        if kind not in self.info.supports:
            return
        events = self._classified(since, until)
        for ev in events:
            if ev.kind == kind:
                yield ev

    # ---- internals ------------------------------------------------------------------------
    def _classified(self, since: datetime, until: datetime) -> list[LedgerEvent]:
        memo = getattr(self, "_memo", None)
        key = (since, until)
        if memo and memo[0] == key:
            return memo[1]
        self.require_credentials()
        own = set(self.addresses)
        bad = [a for a in own if not is_valid_tron_address(a)]
        if bad:
            raise SourceError(f"invalid Tron address: {', '.join(bad)}")
        out: dict[str, LedgerEvent] = {}
        for addr in self.addresses:
            for ev in self._native_events(addr, own, since, until):
                out.setdefault(ev.external_id, ev)
            for ev in self._token_events(addr, own, since, until):
                out.setdefault(ev.external_id, ev)
        res = sorted(out.values(), key=lambda e: (e.ts, e.external_id))
        self._memo = (key, res)
        return res

    def _window(self, since: datetime, until: datetime) -> list[tuple[str, str]]:
        return [("only_confirmed", "true"), ("limit", "200"), ("order_by", "block_timestamp,asc"),
                ("min_timestamp", str(to_ms(since))), ("max_timestamp", str(to_ms(until)))]

    def _build(self, *, txid: str, ext_id: str, ts: datetime, frm: str, to: str, own: set[str],
               asset: str, qty: Decimal, fee: Optional[Decimal], raw: dict) -> Optional[LedgerEvent]:
        """Classify one transfer and apply the dust rule. Returns None when it must be ignored."""
        if qty <= 0:
            return None
        f_own, t_own = frm in own, to in own
        if f_own and t_own:
            kind, account, counter = Kind.TRANSFER, frm, to
        elif f_own:
            kind, account, counter = Kind.WITHDRAWAL, frm, to
        elif t_own:
            kind, account, counter = Kind.DEPOSIT, to, frm
            if qty < self.dust_min:                     # incoming dust / poisoning
                return None
        else:
            return None
        return LedgerEvent(
            source="tron", kind=kind, external_id=ext_id, ts=ts, account_id=account,
            base_asset=asset, base_qty=qty, tx_hash=txid, address=counter, network="TRC20",
            fee_asset="TRX" if fee else None, fee_qty=fee if fee else None, raw=raw,
        )

    def _native_events(self, addr: str, own: set[str], since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        for tx in self._paged(f"/v1/accounts/{addr}/transactions", self._window(since, until)):
            ts = from_ms(tx["block_timestamp"])
            if not (since <= ts < until):
                continue
            ret = (tx.get("ret") or [{}])[0] or {}
            if ret.get("contractRet", "SUCCESS") != "SUCCESS":
                continue
            fee_sun = ret.get("fee")
            if fee_sun is None and (tx.get("net_fee") or tx.get("energy_fee")):
                fee_sun = int(tx.get("net_fee") or 0) + int(tx.get("energy_fee") or 0)
            contracts = (tx.get("raw_data") or {}).get("contract") or []
            for i, c in enumerate(contracts):
                if c.get("type") != "TransferContract":
                    continue
                v = (c.get("parameter") or {}).get("value") or {}
                if "amount" not in v or "owner_address" not in v or "to_address" not in v:
                    continue
                frm, to = hex_to_tron(v["owner_address"]), hex_to_tron(v["to_address"])
                ext = tx["txID"] if len(contracts) == 1 else f"{tx['txID']}:{i}"
                fee = _scale(fee_sun, 6) if (fee_sun and frm in own) else None
                ev = self._build(txid=tx["txID"], ext_id=ext, ts=ts, frm=frm, to=to, own=own, asset="TRX",
                                 qty=_scale(v["amount"], 6), fee=fee, raw=tx)
                if ev:
                    yield ev

    def _token_events(self, addr: str, own: set[str], since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        allow = self.allow_list
        # With an allow-list ask TronGrid for each contract (keeps spam off the wire); without one,
        # a single unfiltered query.
        scopes: list[Optional[str]] = [None] if self.include_all else list(allow)
        counts: dict[tuple, int] = {}
        for contract in scopes:
            params = self._window(since, until) + ([("contract_address", contract)] if contract else [])
            for rec in self._paged(f"/v1/accounts/{addr}/transactions/trc20", params):
                if rec.get("type") != "Transfer":          # Approval records move nothing
                    continue
                info = rec.get("token_info") or {}
                token = info.get("address") or ""
                if not self.include_all and token not in allow:
                    continue
                ts = from_ms(rec["block_timestamp"])
                if not (since <= ts < until):
                    continue
                dec = info.get("decimals")
                if dec is None:
                    raise SourceError(f"TRC20 record {rec.get('transaction_id')} has no token_info.decimals")
                symbol = (allow.get(token) or info.get("symbol") or "").upper() or "UNKNOWN"
                if token not in allow and symbol in set(allow.values()):
                    symbol = f"{symbol}({token[:6]})"      # look-alike of a listed symbol, keep it apart
                # TronGrid exposes no log index; identical records inside one tx get a counter.
                ident = (rec["transaction_id"], token, rec["from"], rec["to"], rec["value"])
                n = counts.get(ident, 0)
                counts[ident] = n + 1
                ext = f"{rec['transaction_id']}:{token}" + (f":{n}" if n else "")
                ev = self._build(txid=rec["transaction_id"], ext_id=ext, ts=ts, frm=rec["from"], to=rec["to"],
                                 own=own, asset=symbol, qty=_scale(rec["value"], dec), fee=None, raw=rec)
                if ev:
                    yield ev


def _label(addrs: list[str]) -> str:
    short = ", ".join(f"{a[:5]}...{a[-4:]}" for a in addrs[:3])
    return f"Tron {short}" + (f" (+{len(addrs) - 3} more)" if len(addrs) > 3 else "")


CONNECTOR = TronConnector
