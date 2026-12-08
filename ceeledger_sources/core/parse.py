"""Strict value parsers shared by the connectors."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from .errors import ParseError


def strict_decimal(v: Any) -> Optional[Decimal]:
    """Decimal from a venue value. ``None`` or ``""`` means "not provided".

    Anything else that is not a finite number raises ``ParseError`` rather than returning
    ``None``, so a corrupt amount can never be mistaken for a missing one.
    """
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        raise ParseError(f"not a number: {str(v)[:40]!r}") from None
    if not d.is_finite():
        raise ParseError(f"not a finite number: {str(v)[:40]!r}")
    return d
