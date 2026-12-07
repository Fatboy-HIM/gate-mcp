"""EVM on-chain connector (Ethereum, BNB Smart Chain, Polygon, Arbitrum, ...) via Etherscan API V2.

Only a PUBLIC wallet address plus a free Etherscan API key is needed. Read-only.

Docs this connector was built from (read 2026-12):
  * https://docs.etherscan.io/api-reference/endpoint/txlist        module=account&action=txlist
  * https://docs.etherscan.io/api-reference/endpoint/tokentx       module=account&action=tokentx
  * https://docs.etherscan.io/api-reference/endpoint/getblocknobytime
  * https://docs.etherscan.io/rate-limits, /supported-chains, /common-error-messages
One key works for every chain (``chainid`` query parameter, V2). API-key parameter is documented as
REQUIRED, so ``api_key`` is a required credential here.

IMPORTANT (docs, 2026-12): BNB Smart Chain (56), Base (8453), OP (10), Avalanche (43114) and Gnosis (100)
are PAID-tier only on Etherscan V2. Ethereum (1), Polygon (137), Arbitrum (42161), Linea (59144) and
others are free (3 calls/s, 100,000 calls/day). A free key asking for BSC gets
"Free API access is not supported for this chain"; this connector reports that per chain and still
imports the chains that work.

Import rule (documented, configurable): same as the Tron connector - zero-value transfers are dropped,
tokens are matched by CONTRACT address against a small stablecoin allow-list (never by symbol, spam
tokens copy symbols), incoming transfers below ``dust_min`` (default 0.01) are dropped, outgoing and
own-wallet moves are never dropped for being small.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator, Optional
from urllib.parse import urlencode

from ..core.base import Connector
from ..core.errors import ApiError, AuthError, RateLimitError, SourceError, SourcePermissionError
from ..core.http import HttpRequest
from ..core.models import AuthField, Kind, LedgerEvent, SourceInfo, VerifyResult
from ..core.signing import from_s

#: chainid -> (network label used by exchanges, native symbol)
CHAINS: dict[int, tuple[str, str]] = {
    1: ("ERC20", "ETH"),
    56: ("BEP20", "BNB"),
    137: ("POLYGON", "POL"),
    42161: ("ARBITRUM", "ETH"),
    8453: ("BASE", "ETH"),
    10: ("OPTIMISM", "ETH"),
    59144: ("LINEA", "ETH"),
}
CHAIN_NAMES = {"ethereum": 1, "eth": 1, "mainnet": 1, "bsc": 56, "bnb": 56, "bep20": 56, "polygon": 137,
               "matic": 137, "arbitrum": 42161, "base": 8453, "optimism": 10, "op": 10, "linea": 59144}
DEFAULT_CHAINS = "1,56"

#: (chainid, lower-case contract) -> canonical symbol. Decimals always come from the API (tokenDecimal):
#: USDT is 6 on Ethereum but 18 on BSC, so they must never be hard-coded.
DEFAULT_TOKENS: dict[tuple[int, str], str] = {
    (1, "0xdac17f958d2ee523a2206206994597c13d831ec7"): "USDT",
    (1, "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"): "USDC",
    (1, "0x6b175474e89094c44da98b954eedeac495271d0f"): "DAI",
    (56, "0x55d398326f99059ff775485246999027b3197955"): "USDT",
    (56, "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d"): "USDC",
    (137, "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"): "USDT",
    (137, "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"): "USDC",
}

_ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_PAGE = 1000
_MAX_PAGES = 2000


def _split(value: str) -> list[str]:
    return [p.strip() for p in (value or "").replace(";", ",").replace("\n", ",").split(",") if p.strip()]


def _flag(value: Optional[str]) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "on")


def _row_id(r: dict) -> tuple:
    return (r.get("hash"), r.get("contractAddress"), r.get("from"), r.get("to"), r.get("value"), r.get("blockNumber"))


def _scale(raw: str | int, decimals: int) -> Decimal:
    return Decimal(f"{int(raw)}E-{int(decimals)}")


def parse_chains(spec: str) -> dict[int, tuple[str, str]]:
    """``"1,56"``, ``"ethereum,bsc"`` or ``"43114:AVAX"`` (custom chain id with its native symbol)."""
    out: dict[int, tuple[str, str]] = {}
    for part in _split(spec or DEFAULT_CHAINS):
        sym = None
        if ":" in part:
            part, sym = part.split(":", 1)
        cid = CHAIN_NAMES.get(part.lower())
        if cid is None:
            try:
                cid = int(part)
            except ValueError:
                raise SourceError(f"unknown chain {part!r}; use a chain id (1, 56, 137, ...) or a name "
                                  f"({', '.join(sorted(CHAIN_NAMES))})")
        net, native = CHAINS.get(cid, (f"CHAIN{cid}", ""))
        if sym:
            native = sym.upper()
        if not native:
            raise SourceError(f"chain {cid} is not built in; give its native symbol as '{cid}:SYMBOL'")
        out[cid] = (net, native)
    return out


class EvmConnector(Connector):
    default_base_url = "https://api.etherscan.io/v2/api"
    min_interval = 0.35              # free tier: 3 calls/second
    _sleep = staticmethod(time.sleep)

    info = SourceInfo(
        slug="evm",
        name="Ethereum / BNB Chain / Polygon wallet (Etherscan)",
        docs_url="https://docs.etherscan.io/api-reference/endpoint/txlist",
        auth_fields=(
            AuthField("address", "Wallet address(es) (0x...)", secret=False,
                      help="Public 0x address. Several addresses: separate with commas; transfers between "
                           "them are tagged as own-wallet TRANSFERs."),
            AuthField("api_key", "Etherscan API key (free)", secret=True, required=True,
                      help="Create one free at etherscan.io/apidashboard. One key covers all chains."),
            AuthField("chains", "Chains (optional)", secret=False, required=False,
                      help="Comma-separated chain ids or names. Default 1,56 (Ethereum + BNB Smart Chain). "
                           "BNB Smart Chain needs a paid Etherscan plan."),
            AuthField("extra_tokens", "Extra tokens to import (optional)", secret=False, required=False,
                      help="Comma-separated chainid:0xcontract pairs, e.g. 56:0xabc...; added to the allow-list."),
            AuthField("include_all_tokens", "Import every token (optional)", secret=False, required=False,
                      help="true = turn the allow-list off (spam tokens will appear)."),
            AuthField("dust_min", "Ignore incoming transfers below (optional)", secret=False, required=False,
                      help="Default 0.01 (of the asset). Zero-value transfers are always ignored."),
        ),
        required_permissions=(),
        supports=frozenset({Kind.DEPOSIT, Kind.WITHDRAWAL, Kind.TRANSFER}),
        p2p="none",
        ip_whitelist="none",
        history_limits="Normal transactions + ERC20/BEP20 token transfers on the chains you pick. Internal "
                       "(contract-sent) native transfers, NFTs and failed-transaction gas are not imported. "
                       "Free key: 3 calls/s, 100,000 calls/day, free chains only (not BSC).",
        region_notes="Etherscan is reachable from Nigeria.",
        status="fixture_tested",
        category="onchain",
    )

    # ---- configuration --------------------------------------------------------------------
    @property
    def addresses(self) -> list[str]:
        seen: dict[str, str] = {}
        for a in _split(self.credentials.get("address", "")):
            seen.setdefault(a.lower(), a)
        return list(seen.values())

    @property
    def chains(self) -> dict[int, tuple[str, str]]:
        return parse_chains(self.credentials.get("chains", ""))

    @property
    def allow_list(self) -> dict[tuple[int, str], str]:
        tokens = dict(DEFAULT_TOKENS)
        for part in _split(self.credentials.get("extra_tokens", "")):
            try:
                cid, contract = part.split(":", 1)
                tokens.setdefault((int(cid), contract.strip().lower()), "")
            except ValueError:
                raise SourceError(f"extra_tokens entries look like 56:0xcontract, got {part!r}")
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
    _last_call = 0.0

    def _call(self, chainid: int, module: str, action: str, **params) -> object:
        """One Etherscan call. Returns the ``result`` payload; maps documented error strings to errors."""
        q = {"chainid": chainid, "module": module, "action": action, **params,
             "apikey": self.credentials.get("api_key", "")}
        for attempt in range(4):
            wait = self.min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                self._sleep(wait)
            self._last_call = time.monotonic()
            resp = self.http.send(HttpRequest("GET", self.base_url, urlencode(q), {"Accept": "application/json"}))
            try:
                body = resp.json()
            except ValueError:
                raise ApiError(resp.status, None, f"non-JSON answer: {resp.text[:200]}")
            if resp.status != 200 or not isinstance(body, dict):
                raise ApiError(resp.status, None, resp.text[:200])
            result = body.get("result")
            if str(body.get("status")) == "1":
                return result
            text = f"{body.get('message', '')} {result if isinstance(result, str) else ''}".strip()
            low = text.lower()
            if isinstance(result, list) or "no transactions found" in low or "no records found" in low:
                return []                                   # valid request, nothing in range
            if "rate limit" in low and "community" not in low:
                self._sleep(1.1 * (attempt + 1))            # per-second limit: back off and retry
                continue
            if "query timeout" in low or "timeout occurred" in low:
                self._sleep(1.5)
                continue
            if "community free api limit" in low:
                raise RateLimitError(text)
            if "invalid api key" in low or "too many invalid api key" in low or "missing/invalid api key" in low:
                raise AuthError(f"Etherscan rejected the API key: {text}")
            if "free api access is not supported" in low:
                raise SourcePermissionError(f"chain {chainid} needs a paid Etherscan plan: {text}")
            raise ApiError(resp.status, body.get("message"), text)
        raise RateLimitError("Etherscan rate limit still exceeded after retries")

    # ---- contract methods -----------------------------------------------------------------
    def ping(self) -> dict:
        probe = self.addresses[0] if self.addresses else "0x" + "0" * 40
        chain = next(iter(self.chains))
        self._call(chain, "account", "txlist", address=probe, startblock=0, endblock=99999999,
                   page=1, offset=1, sort="asc")
        return {"ok": True, "endpoint": self.base_url, "chainid": chain}

    def verify(self) -> VerifyResult:
        addrs = self.addresses
        if not addrs:
            return VerifyResult(False, message="Enter at least one wallet address (0x followed by 40 hex characters).")
        bad = [a for a in addrs if not _ADDR_RE.match(a)]
        if bad:
            return VerifyResult(False, message=f"Not a valid EVM address: {', '.join(bad)}. It must be 0x + 40 "
                                               f"hex characters (42 in total).")
        if not self.credentials.get("api_key"):
            return VerifyResult(False, account_label=_label(addrs),
                                message="An Etherscan API key is required (free at etherscan.io/apidashboard).")
        try:
            chains = self.chains
        except SourceError as e:
            return VerifyResult(False, account_label=_label(addrs), message=str(e))
        ok_chains: list[str] = []
        warnings: list[str] = []
        for cid, (net, _) in chains.items():
            try:
                self._call(cid, "account", "txlist", address=addrs[0], startblock=0, endblock=99999999,
                           page=1, offset=1, sort="asc")
                ok_chains.append(net)
            except AuthError as e:
                return VerifyResult(False, account_label=_label(addrs), message=str(e))
            except SourceError as e:
                warnings.append(f"{net} (chain {cid}): {e}")
        if not ok_chains:
            return VerifyResult(False, account_label=_label(addrs), warnings=warnings,
                                message="Etherscan answered but none of the selected chains could be read.")
        return VerifyResult(True, account_label=_label(addrs),
                            permissions_found=["public address (read-only)"], risky_permissions=[],
                            warnings=warnings, message=f"Readable chains: {', '.join(ok_chains)}.")

    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        if kind not in self.info.supports:
            return
        events, error = self._classified(since, until)
        for ev in events:
            if ev.kind == kind:
                yield ev
        if error:                      # events above are kept by sync(); the error is reported per kind
            raise SourceError(error)

    # ---- internals ------------------------------------------------------------------------
    def _classified(self, since: datetime, until: datetime) -> tuple[list[LedgerEvent], str]:
        memo = getattr(self, "_memo", None)
        key = (since, until)
        if memo and memo[0] == key:
            return memo[1], memo[2]
        self.require_credentials()
        bad = [a for a in self.addresses if not _ADDR_RE.match(a)]
        if bad:
            raise SourceError(f"invalid EVM address: {', '.join(bad)}")
        own = {a.lower() for a in self.addresses}
        out: dict[str, LedgerEvent] = {}
        errors: list[str] = []
        for cid, (net, native) in self.chains.items():
            try:
                for addr in self.addresses:
                    for ev in self._chain_events(cid, net, native, addr.lower(), own, since, until):
                        out.setdefault(ev.external_id, ev)
            except (SourcePermissionError, RateLimitError, ApiError) as e:
                errors.append(f"{net} (chain {cid}): {e}")   # keep the other chains
        res = sorted(out.values(), key=lambda e: (e.ts, e.external_id))
        err = "; ".join(errors)
        if errors and not res and len(errors) == len(self.chains):
            raise SourceError(err)
        self._memo = (key, res, err)
        return res, err

    def _start_block(self, cid: int, since: datetime) -> int:
        try:
            r = self._call(cid, "block", "getblocknobytime", timestamp=int(since.timestamp()), closest="after")
            return max(int(r), 0)
        except (SourceError, ValueError, TypeError):
            return 0                                # local timestamp filtering below keeps results correct

    def _rows(self, cid: int, action: str, addr: str, start: int, since: datetime, until: datetime) -> Iterator[dict]:
        """Block-range paging (never page*offset > 10000): restart from the last block seen.

        Rows of the boundary block are read twice; they are skipped the second time by identity
        (``confirmations`` changes between calls so it is not part of the identity).
        """
        page, seen_start = 1, start
        skip: Counter = Counter()
        for _ in range(_MAX_PAGES):
            rows = self._call(cid, "account", action, address=addr, startblock=seen_start, endblock=99999999,
                              page=page, offset=_PAGE, sort="asc")
            if not isinstance(rows, list):
                raise ApiError(200, None, f"unexpected result for {action}: {str(rows)[:100]}")
            for r in rows:
                ident = _row_id(r)
                if skip[ident] > 0:
                    skip[ident] -= 1
                    continue
                if from_s(r["timeStamp"]) >= until:
                    return
                yield r
            if len(rows) < _PAGE:
                return
            last_block = int(rows[-1]["blockNumber"])
            if last_block > seen_start:
                seen_start, page = last_block, 1
                skip = Counter(_row_id(r) for r in rows if int(r["blockNumber"]) == last_block)
            else:
                page += 1                             # one block holds more than a full page
        raise SourceError("Etherscan paging did not terminate; aborting")

    def _chain_events(self, cid: int, net: str, native: str, me: str, own: set[str],
                      since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        start = self._start_block(cid, since)
        allow = self.allow_list
        emitted: set[str] = set()

        # native coin: normal transactions
        for r in self._rows(cid, "txlist", me, start, since, until):
            ts = from_s(r["timeStamp"])
            if ts < since or r.get("isError") == "1" or r.get("txreceipt_status") == "0":
                continue
            if not r.get("to"):                                       # contract creation
                continue
            fee = None
            if r["from"].lower() in own and r.get("gasUsed") and r.get("gasPrice"):
                fee = _scale(int(r["gasUsed"]) * int(r["gasPrice"]), 18)
            ev = self._build(cid, net, ext=f"{cid}:{r['hash']}", txid=r["hash"], ts=ts, frm=r["from"].lower(),
                             to=r["to"].lower(), own=own, asset=native, qty=_scale(r["value"], 18),
                             fee=fee, fee_asset=native, raw=r)
            if ev and ev.external_id not in emitted:
                emitted.add(ev.external_id)
                yield ev

        # tokens
        counts: dict[tuple, int] = {}
        for r in self._rows(cid, "tokentx", me, start, since, until):
            ts = from_s(r["timeStamp"])
            if ts < since:
                continue
            contract = r["contractAddress"].lower()
            canon = allow.get((cid, contract))
            if canon is None and not self.include_all:
                continue
            # Etherscan exposes no log index; identical records inside one tx get a counter.
            ident = (r["hash"], contract, r["from"].lower(), r["to"].lower(), r["value"])
            n = counts.get(ident, 0)
            counts[ident] = n + 1
            ext = f"{cid}:{r['hash']}:{contract}" + (f":{n}" if n else "")
            symbol = (canon or r.get("tokenSymbol") or "").upper() or "UNKNOWN"
            if canon is None and symbol in set(allow.values()):
                symbol = f"{symbol}({contract[:8]})"        # look-alike of a listed symbol, keep it apart
            ev = self._build(cid, net, ext=ext, txid=r["hash"], ts=ts, frm=r["from"].lower(), to=r["to"].lower(),
                             own=own, asset=symbol, qty=_scale(r["value"], int(r["tokenDecimal"] or 0)),
                             fee=None, fee_asset=None, raw=r)
            if ev:
                yield ev

    def _build(self, cid: int, net: str, *, ext: str, txid: str, ts: datetime, frm: str, to: str, own: set[str],
               asset: str, qty: Decimal, fee: Optional[Decimal], fee_asset: Optional[str],
               raw: dict) -> Optional[LedgerEvent]:
        if qty <= 0:
            return None
        f_own, t_own = frm in own, to in own
        if f_own and t_own:
            kind, account, counter = Kind.TRANSFER, frm, to
        elif f_own:
            kind, account, counter = Kind.WITHDRAWAL, frm, to
        elif t_own:
            kind, account, counter = Kind.DEPOSIT, to, frm
            if qty < self.dust_min:
                return None
        else:
            return None
        return LedgerEvent(
            source="evm", kind=kind, external_id=ext, ts=ts, account_id=account, base_asset=asset, base_qty=qty,
            tx_hash=txid, address=counter, network=net,
            fee_asset=fee_asset if fee else None, fee_qty=fee if fee else None, raw={"chainid": cid, **raw},
        )


def _label(addrs: list[str]) -> str:
    short = ", ".join(f"{a[:6]}...{a[-4:]}" for a in addrs[:3])
    return f"EVM {short}" + (f" (+{len(addrs) - 3} more)" if len(addrs) > 3 else "")


CONNECTOR = EvmConnector
