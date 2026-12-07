"""HMAC and timestamp helpers. Every connector takes an injectable ``clock`` (returns epoch seconds)
so signatures are reproducible in tests."""
from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime, timezone


def hmac_hex(secret: str, message: str, algo: str = "sha256") -> str:
    return hmac.new(secret.encode(), message.encode(), getattr(hashlib, algo)).hexdigest()


def hmac_b64(secret: str, message: str, algo: str = "sha256") -> str:
    return base64.b64encode(hmac.new(secret.encode(), message.encode(), getattr(hashlib, algo)).digest()).decode()


def sha512_hex(message: str) -> str:
    return hashlib.sha512(message.encode()).hexdigest()


def epoch_ms(clock_seconds: float) -> int:
    return int(clock_seconds * 1000)


def iso_ms_z(clock_seconds: float) -> str:
    """e.g. 2026-11-08T09:30:12.345Z (OKX style)."""
    dt = datetime.fromtimestamp(clock_seconds, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def to_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def from_ms(ms: int | str) -> datetime:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc)


def from_s(s: int | str | float) -> datetime:
    return datetime.fromtimestamp(float(s), tz=timezone.utc)
