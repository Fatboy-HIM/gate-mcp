"""Inject the live connector catalog and setup guides into the CeeLedger prototype page.

    python scripts/build_sources_data.py path/to/index.html

Replaces the block between /*SOURCES:BEGIN*/ and /*SOURCES:END*/ with ``const SOURCES = [...]``.
Platforms we plan to support but have no connector for yet are listed with status "planned".
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ceeledger_sources.catalog import DOCS_DIR, build_catalog  # noqa: E402

PLANNED = [
    ("binance", "Binance", "exchange"), ("bybit", "Bybit", "exchange"), ("okx", "OKX", "exchange"),
    ("kucoin", "KuCoin", "exchange"), ("gate", "Gate", "exchange"), ("bitget", "Bitget", "exchange"),
    ("mexc", "MEXC", "exchange"), ("quidax", "Quidax", "exchange"), ("luno", "Luno", "exchange"),
    ("roqqu", "Roqqu", "exchange"), ("busha", "Busha", "ramp"), ("breet", "Breet", "ramp"),
    ("yellowcard", "Yellow Card", "ramp"), ("spenda", "Spenda", "ramp"), ("noones", "Noones", "p2p"),
    ("paxful", "Paxful", "p2p"), ("remitano", "Remitano", "p2p"), ("tron", "Tron wallet", "onchain"),
    ("evm", "Ethereum / BNB Chain wallet", "onchain"), ("bitcoin", "Bitcoin wallet", "onchain"),
]


def build() -> list[dict]:
    have = {e["slug"]: e for e in build_catalog()}
    out = []
    for slug, name, cat in PLANNED:
        e = have.pop(slug, None) or {
            "slug": slug, "name": name, "category": cat, "status": "planned", "docs_url": "", "p2p": "none",
            "ip_whitelist": "optional", "supports": [], "required_permissions": [], "history_limits": "",
            "region_notes": "", "auth_fields": [], "guide": None,
        }
        e["name"] = name              # short display name for the UI
        out.append(e)
    out.extend(have.values())          # connectors that are not in PLANNED
    for e in out:
        g = DOCS_DIR / f"{e['slug']}.md"
        e["guide_md"] = g.read_text(encoding="utf-8") if g.exists() else ""
    return out


def main(path: str) -> None:
    p = Path(path)
    html = p.read_text(encoding="utf-8")
    data = json.dumps(build(), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    new = f"/*SOURCES:BEGIN*/const SOURCES={data};/*SOURCES:END*/"
    html, n = re.subn(r"/\*SOURCES:BEGIN\*/.*?/\*SOURCES:END\*/", lambda _m: new, html, flags=re.S)
    if n != 1:
        raise SystemExit("marker block not found exactly once")
    p.write_text(html, encoding="utf-8")
    print(f"injected {len(json.loads(data.replace('<\\\\/', '</')))} sources")


if __name__ == "__main__":
    main(sys.argv[1])
