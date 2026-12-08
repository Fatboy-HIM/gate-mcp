"""Bitcoin on-chain connector via the public mempool.space / Blockstream (Esplora) REST API.

Public address only, no key, read-only. Both services speak the same Esplora format, so ``base_url``
can point at ``https://blockstream.info/api`` instead of the default ``https://mempool.space/api``.

Docs this connector was built from (read 2026-12):
  * https://mempool.space/docs/api/rest  (Address, Address Transactions Chain)
  * https://github.com/Blockstream/esplora/blob/master/API.md  (``/address/:a/txs/chain[/:last_seen_txid]``,
    "Transaction format": vin[].prevout, vout[].scriptpubkey_address, amounts in satoshis)

Per transaction the connector looks at ALL supplied addresses together:
  * no input of ours            -> DEPOSIT   of the sum paid to our addresses
  * input(s) of ours, and every output goes back to our addresses -> TRANSFER (own-wallet move; the amount
                                  that reached an address which did not fund the tx, change excluded)
  * input(s) of ours, some output to a foreign address            -> WITHDRAWAL of the foreign outputs
    (change returning to our addresses is not counted); the miner fee is attached when every input is ours.
Only confirmed transactions are imported. Incoming outputs below ``dust_min`` BTC (default 0.00001 =
1,000 sats) are dropped as dust; this also hides the 546-sat "dust attack" outputs.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator, Optional
from urllib.parse import quote

from ..core.base import Connector
from ..core.errors import ApiError, SourceError
from ..core.http import HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, SourceInfo, VerifyResult
from ..core.signing import from_s

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BECH = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_MAX_PAGES = 2000


# --- address validation (checksums, so typos are caught before any request) ---------------------
def _b58check(addr: str) -> Optional[int]:
    import hashlib
    n = 0
    for ch in addr:
        i = _B58.find(ch)
        if i < 0:
            return None
        n = n * 58 + i
    raw = n.to_bytes(25, "big") if n.bit_length() <= 200 else b""
    if len(raw) != 25 or len(addr) - len(addr.lstrip("1")) != len(raw) - len(raw.lstrip(b"\x00")):
        return None
    if hashlib.sha256(hashlib.sha256(raw[:21]).digest()).digest()[:4] != raw[21:]:
        return None
    return raw[0]


def _bech32_polymod(values: list[int]) -> int:
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if (top >> i) & 1 else 0
    return chk


def is_valid_btc_address(addr: str) -> bool:
    """Mainnet P2PKH (1...), P2SH (3...), bech32 (bc1q...) and bech32m/taproot (bc1p...)."""
    if addr.lower().startswith("bc1"):
        if addr != addr.lower() and addr != addr.upper():
            return False
        a = addr.lower()
        pos = a.rfind("1")
        hrp, data = a[:pos], a[pos + 1:]
        if hrp != "bc" or len(data) < 7 or any(c not in _BECH for c in data):
            return False
        vals = [_BECH.find(c) for c in data]
        const = _bech32_polymod([ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp] + vals)
        witver = vals[0]
        return (const == 1 and witver == 0) or (const == 0x2BC830A3 and witver >= 1)
    return _b58check(addr) in (0x00, 0x05)


def _split(value: str) -> list[str]:
    return [p.strip() for p in (value or "").replace(";", ",").replace("\n", ",").split(",") if p.strip()]


def _btc(sats: int) -> Decimal:
    return Decimal(f"{int(sats)}E-8")


# --- connector ---------------------------------------------------------------------------------
class BitcoinConnector(Connector):
    default_base_url = "https://mempool.space/api"
    extra_allowed_hosts = ('blockstream.info',)

    info = SourceInfo(
        slug="bitcoin",
        name="Bitcoin wallet (mempool.space)",
        docs_url="https://mempool.space/docs/api/rest",
        auth_fields=(
            AuthField("address", "Bitcoin address(es)", secret=False,
                      help="Public address (1..., 3..., bc1q... or bc1p...). Several addresses: separate with "
                           "commas. Extended public keys (xpub) are not supported - list the addresses you use."),
            AuthField("dust_min", "Ignore incoming amounts below, in BTC (optional)", secret=False, required=False,
                      help="Default 0.00001 (1,000 sats). Zero-value outputs are always ignored."),
        ),
        required_permissions=(),
        supports=frozenset({Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.TRANSFER}),
        p2p="none",
        ip_whitelist="none",
        history_limits="Confirmed transactions only, 25 per request, newest first. Public servers rate-limit "
                       "(HTTP 429) heavy use; addresses with thousands of transactions sync slowly.",
        region_notes="mempool.space and blockstream.info are reachable from Nigeria.",
        status="fixture_tested",
        category="onchain",
    )

    @property
    def addresses(self) -> list[str]:
        return list(dict.fromkeys(_split(self.credentials.get("address", ""))))

    @property
    def dust_min(self) -> Decimal:
        raw = (self.credentials.get("dust_min") or "").strip()
        if not raw:
            return Decimal("0.00001")
        try:
            return Decimal(raw)
        except InvalidOperation:
            raise SourceError(f"dust_min must be a number, got {raw!r}")

    # ---- http -----------------------------------------------------------------------------
    def _get(self, path: str):
        resp = self.http.send(HttpRequest("GET", f"{self.base_url}{path}", "", {"Accept": "application/json"}))
        if resp.status != 200:
            raise ApiError(resp.status, None, resp.text[:200])
        try:
            return resp.json()
        except ValueError:
            return resp.text.strip()           # e.g. /blocks/tip/height is plain text

    # ---- contract methods -----------------------------------------------------------------
    def ping(self) -> dict:
        return {"ok": True, "tip_height": int(self._get("/blocks/tip/height")), "endpoint": self.base_url}

    def verify(self) -> VerifyResult:
        addrs = self.addresses
        if not addrs:
            return VerifyResult(False, message="Enter at least one Bitcoin address.")
        bad = [a for a in addrs if not is_valid_btc_address(a)]
        if bad:
            return VerifyResult(False, message=f"Not a valid Bitcoin address: {', '.join(bad)}. Mainnet addresses "
                                               f"start with 1, 3 or bc1; xpub keys are not accepted.")
        label = _label(addrs)
        try:
            info = self._get(f"/address/{quote(addrs[0])}")
        except SourceError as e:
            return VerifyResult(False, account_label=label, message=f"Explorer check failed: {e}")
        if not isinstance(info, dict) or "chain_stats" not in info:
            return VerifyResult(False, account_label=label, message="Unexpected answer from the explorer.")
        warnings = []
        if info["chain_stats"].get("tx_count", 0) > 5000:
            warnings.append("This address has thousands of transactions; the first sync will be slow.")
        return VerifyResult(True, account_label=label, permissions_found=["public address (read-only)"],
                            risky_permissions=[], warnings=warnings,
                            message=f"Address format is valid; {info['chain_stats'].get('tx_count', 0)} "
                                    f"confirmed transactions on chain.")

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        if kind not in self.info.supports:
            return
        for ev in self._classified(since, until):
            if ev.kind == kind:
                yield ev

    # ---- internals ------------------------------------------------------------------------
    def _address_txs(self, addr: str, since: datetime, until: datetime) -> Iterator[dict]:
        """Walk ``/txs/chain[/last_seen_txid]`` (newest first) back to ``since``."""
        last: Optional[str] = None
        for _ in range(_MAX_PAGES):
            path = f"/address/{quote(addr)}/txs/chain" + (f"/{last}" if last else "")
            page = self._get(path)
            if not isinstance(page, list):
                raise ApiError(200, None, f"unexpected answer for {path}")
            if not page:
                return
            for tx in page:
                st = tx.get("status") or {}
                if not st.get("confirmed") or st.get("block_time") is None:
                    continue
                ts = from_s(st["block_time"])
                if since <= ts < until:
                    yield tx
            oldest = page[-1].get("status") or {}
            if oldest.get("block_time") is not None and from_s(oldest["block_time"]) < since:
                return
            last = page[-1]["txid"]
        raise SourceError("explorer paging did not terminate; aborting")

    def _classified(self, since: datetime, until: datetime) -> list[LedgerEvent]:
        memo = getattr(self, "_memo", None)
        key = (since, until)
        if memo and memo[0] == key:
            return memo[1]
        self.require_credentials()
        addrs = self.addresses
        bad = [a for a in addrs if not is_valid_btc_address(a)]
        if bad:
            raise SourceError(f"invalid Bitcoin address: {', '.join(bad)}")
        own = set(addrs)
        txs: dict[str, dict] = {}
        for a in addrs:
            for tx in self._address_txs(a, since, until):
                txs.setdefault(tx["txid"], tx)
        events = [ev for tx in txs.values() if (ev := self._classify(tx, own))]
        events.sort(key=lambda e: (e.ts, e.external_id))
        self._memo = (key, events)
        return events

    def _classify(self, tx: dict, own: set[str]) -> Optional[LedgerEvent]:
        txid = tx["txid"]
        ts = from_s(tx["status"]["block_time"])
        vin, vout = tx.get("vin") or [], tx.get("vout") or []

        in_own: dict[str, int] = {}          # our inputs: address -> sats
        in_foreign: dict[str, int] = {}
        coinbase = False
        for i in vin:
            if i.get("is_coinbase"):
                coinbase = True
                continue
            p = i.get("prevout")
            if not p:
                raise SourceError(f"tx {txid}: explorer returned an input without prevout; cannot classify")
            a = p.get("scriptpubkey_address")
            bucket = in_own if a in own else in_foreign
            bucket[a or "?"] = bucket.get(a or "?", 0) + int(p["value"])

        out_own: dict[str, int] = {}
        out_foreign: dict[str, int] = {}
        for o in vout:
            a, v = o.get("scriptpubkey_address"), int(o.get("value", 0))
            if v == 0:
                continue                                     # OP_RETURN and other zero-value outputs
            if a in own:
                out_own[a] = out_own.get(a, 0) + v
            else:
                out_foreign[a or "non-standard"] = out_foreign.get(a or "non-standard", 0) + v

        base = dict(source="bitcoin", external_id=txid, ts=ts, base_asset="BTC", tx_hash=txid, network="BTC",
                    raw=tx)

        if not in_own:                                        # nothing of ours is spent: a deposit
            total = sum(out_own.values())
            if total <= 0:
                return None
            qty = _btc(total)
            if qty < self.dust_min:
                return None
            account = max(out_own, key=out_own.get)
            sender = "coinbase" if coinbase else max(in_foreign, key=in_foreign.get, default=None)
            return LedgerEvent(kind=Kind.DEPOSIT, account_id=account, base_qty=qty, address=sender, **base)

        account = max(in_own, key=in_own.get)
        fee_sats = tx.get("fee")
        fee_ours = fee_sats if (fee_sats and not in_foreign and not coinbase) else None
        fee_kw = dict(fee_asset="BTC", fee_qty=_btc(fee_ours)) if fee_ours else {}
        if not out_foreign:                                   # everything stayed in our wallet(s)
            # Pay-to-other-own-address: count what reached addresses that did not fund the tx; the rest is
            # change. A pure consolidation / self-send (no such address) counts every output.
            dest = {a: v for a, v in out_own.items() if a not in in_own} or out_own
            moved = sum(dest.values())
            if moved <= 0:
                return None
            counter = max(dest, key=dest.get)
            return LedgerEvent(kind=Kind.TRANSFER, account_id=account, base_qty=_btc(moved), address=counter,
                               **fee_kw, **base)
        sent = sum(out_foreign.values())
        counter = max(out_foreign, key=out_foreign.get)
        return LedgerEvent(kind=Kind.WITHDRAWAL, account_id=account, base_qty=_btc(sent), address=counter,
                           **fee_kw, **base)


def _label(addrs: list[str]) -> str:
    short = ", ".join(f"{a[:6]}...{a[-4:]}" for a in addrs[:3])
    return f"Bitcoin {short}" + (f" (+{len(addrs) - 3} more)" if len(addrs) > 3 else "")


CONNECTOR = BitcoinConnector
