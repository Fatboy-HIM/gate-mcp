from __future__ import annotations

import importlib
import pkgutil
from typing import Type

from .base import Connector

_CACHE: dict[str, Type[Connector]] | None = None


def discover(refresh: bool = False) -> dict[str, Type[Connector]]:
    """Import every module in ``ceeledger_sources.connectors`` that defines ``CONNECTOR``."""
    global _CACHE
    if _CACHE is not None and not refresh:
        return _CACHE
    from .. import connectors

    found: dict[str, Type[Connector]] = {}
    for m in pkgutil.iter_modules(connectors.__path__):
        if m.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{connectors.__name__}.{m.name}")
        cls = getattr(mod, "CONNECTOR", None)
        if cls is not None:
            found[cls.info.slug] = cls
    _CACHE = dict(sorted(found.items()))
    return _CACHE


def get(slug: str) -> Type[Connector]:
    reg = discover()
    if slug not in reg:
        raise KeyError(f"unknown source '{slug}'. Available: {', '.join(reg)}")
    return reg[slug]
