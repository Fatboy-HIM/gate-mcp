"""Machine-readable catalog of every registered source: powers the CeeLedger Sources page."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import registry

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs" / "sources"


def entry(cls) -> dict[str, Any]:
    i = cls.info
    guide = DOCS_DIR / f"{i.slug}.md"
    return {
        "slug": i.slug,
        "name": i.name,
        "category": i.category,
        "status": i.status,
        "docs_url": i.docs_url,
        "p2p": i.p2p,
        "ip_whitelist": i.ip_whitelist,
        "supports": sorted(k.value for k in i.supports),
        "required_permissions": list(i.required_permissions),
        "history_limits": i.history_limits,
        "region_notes": i.region_notes,
        "auth_fields": [
            {"name": f.name, "label": f.label, "secret": f.secret, "required": f.required, "help": f.help}
            for f in i.auth_fields
        ],
        "guide": f"docs/sources/{i.slug}.md" if guide.exists() else None,
    }


def build_catalog() -> list[dict[str, Any]]:
    return [entry(c) for c in registry.discover(refresh=True).values()]


def write_catalog(path: str | Path) -> int:
    data = build_catalog()
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(data)
