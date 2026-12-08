"""Fingerprints and the append-only audit hash chain."""
import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Iterable, Optional

GENESIS = "genesis"


def _default(o):
    if isinstance(o, Decimal):
        return format(o, "f")
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError("cannot serialise %s" % type(o).__name__)


def canonical_json(obj) -> str:
    """Stable text for hashing: sorted keys, no spaces, Decimals as plain strings, no NaN."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=_default)


def fingerprint(snapshot) -> str:
    return hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest()


def chain_hash(prev_hash: str, ts: str, actor: str, action: str, detail) -> str:
    # A JSON list is unambiguous, unlike joining fields with a separator that a field might contain.
    return hashlib.sha256(canonical_json([prev_hash, ts, actor, action, detail]).encode("utf-8")).hexdigest()


def verify_chain(entries: Iterable[dict]) -> Optional[int]:
    """entries oldest first, each with ts, actor, action, detail, entry_hash. Returns None if intact,
    otherwise the index of the first entry whose stored hash does not match its content."""
    prev = GENESIS
    for i, e in enumerate(entries):
        if chain_hash(prev, e["ts"], e["actor"], e["action"], e["detail"]) != e["entry_hash"]:
            return i
        prev = e["entry_hash"]
    return None
