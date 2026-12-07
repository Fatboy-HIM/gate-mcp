"""Incremental-sync cursors. A small JSON file: {slug: {kind: last_ts_iso}}.

Re-sync always starts ``overlap`` before the cursor so late-settling records (pending P2P orders,
confirming deposits) are picked up; the sync layer de-duplicates on (source, kind, external_id).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .core.models import SyncResult

OVERLAP = timedelta(days=2)


class SyncState:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict[str, dict[str, str]] = {}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def since_for(self, slug: str, default: datetime) -> datetime:
        stamps = [datetime.fromisoformat(v) for v in self.data.get(slug, {}).values() if v]
        if not stamps:
            return default
        return min(stamps) - OVERLAP

    def record(self, res: SyncResult) -> None:
        slot = self.data.setdefault(res.source, {})
        for kind, cov in res.coverage.items():
            if kind in res.errors or not cov.get("last"):
                continue          # never advance past a failed kind
            slot[kind] = cov["last"]
        if res.until and not res.errors:
            slot["_until"] = res.until.astimezone(timezone.utc).isoformat()

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_when(s: Optional[str], default: datetime) -> datetime:
    if not s:
        return default
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
