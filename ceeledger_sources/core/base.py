"""Connector contract. One subclass per platform, in ``ceeledger_sources/connectors/<slug>.py``.

Each connector module must expose a module-level ``CONNECTOR = <ClassName>`` so the registry can
auto-discover it without editing shared files.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Callable, ClassVar, Iterable, Iterator, Mapping, Optional

from .errors import SourceError, UnsupportedError
from .http import HttpClient
from .models import Kind, LedgerEvent, SourceInfo, SyncResult, VerifyResult


def _check_base_url(candidate: str, default: str, extra_hosts: "tuple[str, ...]" = ()) -> None:
    """A custom base URL must be HTTPS and on the connector's own host or a listed official one.

    Signed requests carry the user's API secret. Letting the host be set freely would let a
    mistyped or malicious URL receive it, so the host is pinned to the connector's own.
    """
    from urllib.parse import urlsplit

    cand, dflt = urlsplit(candidate), urlsplit(default)
    allowed = {(dflt.hostname or "").lower(), *(h.lower() for h in extra_hosts)}
    if cand.scheme != "https" or not cand.hostname or cand.hostname.lower() not in allowed:
        raise ValueError(f"base_url must be an https URL on one of {sorted(allowed)}; refusing {cand.hostname!r}")


class Connector(ABC):
    info: ClassVar[SourceInfo]
    default_base_url: ClassVar[str] = ""
    extra_allowed_hosts: ClassVar[tuple[str, ...]] = ()   # other official hosts (sandbox, alternate indexers)

    def __init__(
        self,
        credentials: Mapping[str, str],
        http: Optional[HttpClient] = None,
        clock: Callable[[], float] = time.time,
        base_url: Optional[str] = None,
    ) -> None:
        self.credentials = dict(credentials)
        self.http = http or HttpClient()
        self.clock = clock
        if base_url:
            _check_base_url(base_url, self.default_base_url, self.extra_allowed_hosts)
        self.base_url = (base_url or self.default_base_url).rstrip("/")
        missing = [f.name for f in self.info.auth_fields if f.required and not self.credentials.get(f.name)]
        if missing and type(self).__name__ != "_Probe":
            self._missing = missing
        else:
            self._missing = []

    def require_credentials(self) -> None:
        if self._missing:
            raise SourceError(f"missing credentials for {self.info.slug}: {', '.join(self._missing)}")

    # --- required -----------------------------------------------------------------------------
    @abstractmethod
    def ping(self) -> dict:
        """Unauthenticated reachability check (public time/status endpoint). Returns a small dict."""

    @abstractmethod
    def verify(self) -> VerifyResult:
        """ONE authenticated, read-only call. Report which permissions the key has and flag risky ones
        (trading, withdrawal, transfer) in ``risky_permissions``. Never place or cancel anything."""

    @abstractmethod
    def fetch(self, kind: Kind, since: datetime, until: datetime) -> Iterator[LedgerEvent]:
        """Yield normalised events of ``kind`` with since <= ts < until, oldest first where possible.
        Handle pagination and time-window limits internally."""

    # --- provided -----------------------------------------------------------------------------
    def sync(self, since: datetime, until: datetime, kinds: Optional[Iterable[Kind]] = None) -> SyncResult:
        self.require_credentials()
        res = SyncResult(source=self.info.slug, since=since, until=until)
        seen: set[tuple[str, str, str]] = set()
        wanted = list(kinds) if kinds else sorted(self.info.supports, key=lambda k: k.value)
        for kind in wanted:
            if kind not in self.info.supports:
                res.errors[kind.value] = str(UnsupportedError(f"{self.info.slug} does not provide {kind.value}"))
                continue
            first = last = None
            try:
                for ev in self.fetch(kind, since, until):
                    if ev.dedupe_key in seen:
                        continue
                    seen.add(ev.dedupe_key)
                    res.events.append(ev)
                    first = ev.ts if first is None or ev.ts < first else first
                    last = ev.ts if last is None or ev.ts > last else last
            except SourceError as e:      # one kind failing must not lose the others
                res.errors[kind.value] = str(e)
            res.coverage[kind.value] = {
                "first": first.isoformat() if first else "",
                "last": last.isoformat() if last else "",
                "note": self.info.history_limits,
            }
        res.events.sort(key=lambda e: e.ts)
        return res
