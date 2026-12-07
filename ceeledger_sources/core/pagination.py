"""Helpers for APIs that limit the time window per call or page by cursor/id."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterator


def iter_windows(since: datetime, until: datetime, max_days: float) -> Iterator[tuple[datetime, datetime]]:
    """Yield consecutive [start, end) windows no longer than ``max_days``, oldest first."""
    if since >= until:
        return
    step = timedelta(days=max_days)
    start = since
    while start < until:
        end = min(start + step, until)
        yield start, end
        start = end
