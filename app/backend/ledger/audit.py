"""Append-only audit trail with a hash chain (see taxengine.integrity)."""
import json

from django.db import transaction
from django.utils import timezone

from taxengine import GENESIS, canonical_json, chain_hash, verify_chain

from .models import AuditEntry, Workspace


def append(workspace, actor, action, detail=None):
    """Add one entry. The workspace row is locked first so two writers cannot take the same sequence
    number (a real lock on PostgreSQL; SQLite serialises writers anyway)."""
    detail = json.loads(canonical_json(detail or {}))  # exactly what a JSONField will give back
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        last = AuditEntry.objects.filter(workspace=workspace).order_by("-seq").first()
        seq = last.seq + 1 if last else 1
        prev = last.entry_hash if last else GENESIS
        ts = timezone.now().replace(microsecond=0).isoformat()
        name = getattr(actor, "get_username", lambda: str(actor))()
        return AuditEntry.objects.create(
            workspace=workspace, seq=seq, ts=ts, actor=name, action=action, detail=detail,
            prev_hash=prev, entry_hash=chain_hash(prev, ts, name, action, detail),
        )


def verify(workspace):
    """Return {intact, entries, first_bad_seq}. Also catches gaps in the sequence."""
    rows = list(AuditEntry.objects.filter(workspace=workspace).order_by("seq"))
    for expected, e in enumerate(rows, start=1):
        if e.seq != expected:
            return {"intact": False, "entries": len(rows), "first_bad_seq": expected}
    bad = verify_chain([{"ts": e.ts, "actor": e.actor, "action": e.action, "detail": e.detail, "entry_hash": e.entry_hash} for e in rows])
    return {"intact": bad is None, "entries": len(rows), "first_bad_seq": None if bad is None else rows[bad].seq}
