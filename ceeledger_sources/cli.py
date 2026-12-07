"""CeeLedger sources CLI.

    python -m ceeledger_sources list
    python -m ceeledger_sources guide binance
    python -m ceeledger_sources ping binance
    python -m ceeledger_sources verify binance
    python -m ceeledger_sources sync binance --since 2025-01-01 --out binance.jsonl [--state state.json]
    python -m ceeledger_sources catalog --out catalog.json

Credentials are read from environment variables ``CEELEDGER_<SLUG>_<FIELD>`` (e.g. CEELEDGER_BINANCE_API_KEY)
or, for anything missing, prompted on the terminal (secrets are not echoed). They are never accepted as
command-line arguments, because arguments end up in shell history and process lists.
Keys that can trade or withdraw are refused unless you pass --allow-risky-key.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .catalog import DOCS_DIR, build_catalog, write_catalog
from .core import registry
from .core.errors import SourceError
from .core.models import Kind
from .state import SyncState, parse_when


def _creds(cls, interactive: bool = True) -> dict[str, str]:
    out: dict[str, str] = {}
    for f in cls.info.auth_fields:
        env = f"CEELEDGER_{cls.info.slug}_{f.name}".upper()
        val = os.environ.get(env, "")
        if not val and interactive and sys.stdin.isatty():
            prompt = f"{f.label}{'' if f.required else ' (optional, Enter to skip)'}: "
            val = getpass.getpass(prompt) if f.secret else input(prompt)
        if val:
            out[f.name] = val.strip()
    return out


def _build(slug: str, interactive: bool = True):
    cls = registry.get(slug)
    return cls(_creds(cls, interactive))


def cmd_list(_a) -> int:
    rows = build_catalog()
    print(f"{'slug':<12}{'name':<22}{'category':<10}{'status':<15}p2p      supports")
    for r in rows:
        print(f"{r['slug']:<12}{r['name']:<22}{r['category']:<10}{r['status']:<15}{r['p2p']:<9}{', '.join(r['supports'])}")
    return 0


def cmd_guide(a) -> int:
    path = DOCS_DIR / f"{a.slug}.md"
    if not path.exists():
        print(f"No guide for '{a.slug}'. Try: python -m ceeledger_sources list", file=sys.stderr)
        return 2
    print(path.read_text(encoding="utf-8"))
    return 0


def cmd_ping(a) -> int:
    print(json.dumps(_build(a.slug, interactive=False).ping(), indent=2, default=str))
    return 0


def _verify(conn, allow_risky: bool) -> bool:
    res = conn.verify()
    print(("OK  " if res.ok else "FAIL"), res.account_label or "", res.message or "")
    if res.permissions_found:
        print("  permissions:", ", ".join(res.permissions_found))
    for w in res.warnings:
        print("  warning:", w)
    if res.risky_permissions:
        print("  RISKY key rights found:", ", ".join(res.risky_permissions))
        print("  Create a new key with read-only rights. CeeLedger never needs to trade or withdraw.")
        if not allow_risky:
            return False
    return res.ok


def cmd_verify(a) -> int:
    # Exit 0 only for a working key with no trading/withdrawal rights.
    return 0 if _verify(_build(a.slug), allow_risky=False) else 1


def cmd_sync(a) -> int:
    conn = _build(a.slug)
    if not _verify(conn, allow_risky=a.allow_risky_key):
        print("Refusing to sync: key check failed (see above).", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc)
    until = parse_when(a.until, now)
    default_since = parse_when(a.since, now - timedelta(days=365))
    state = SyncState(a.state) if a.state else None
    since = default_since if (a.since or not state) else state.since_for(a.slug, default_since)
    kinds = [Kind(k) for k in a.kinds.split(",")] if a.kinds else None
    res = conn.sync(since, until, kinds)
    if state:
        state.record(res)
        state.save()
    lines = [json.dumps(e.to_dict(include_raw=a.raw), ensure_ascii=False) for e in res.events]
    if a.out and a.out != "-":
        Path(a.out).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    else:
        print("\n".join(lines))
    print(f"\n{len(res.events)} events from {since:%Y-%m-%d} to {until:%Y-%m-%d}", file=sys.stderr)
    for k, c in sorted(res.coverage.items()):
        print(f"  {k:<16} {c.get('first','')[:10] or '-'} .. {c.get('last','')[:10] or '-'}", file=sys.stderr)
    for k, m in res.errors.items():
        print(f"  ERROR {k}: {m}", file=sys.stderr)
    return 0 if not res.errors else 3


def cmd_catalog(a) -> int:
    n = write_catalog(a.out)
    print(f"wrote {n} sources to {a.out}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m ceeledger_sources", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    for name, fn in (("guide", cmd_guide), ("ping", cmd_ping), ("verify", cmd_verify)):
        s = sub.add_parser(name)
        s.add_argument("slug")
        s.set_defaults(fn=fn)
    s = sub.add_parser("sync")
    s.add_argument("slug")
    s.add_argument("--since")
    s.add_argument("--until")
    s.add_argument("--kinds", help="comma list, e.g. trade,p2p_order,deposit")
    s.add_argument("--out", default="-")
    s.add_argument("--state", help="cursor file for incremental syncs")
    s.add_argument("--raw", action="store_true", help="include the venue's original record")
    s.add_argument("--allow-risky-key", action="store_true")
    s.set_defaults(fn=cmd_sync)
    s = sub.add_parser("catalog")
    s.add_argument("--out", default="catalog.json")
    s.set_defaults(fn=cmd_catalog)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2
    except SourceError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
