"""Show open personal data breaches and what is still owed (Nigeria Data Protection Act 2023, s.40).

Exits with status 1 when a breach that must be reported has passed the 72-hour mark without the Commission being
told, or a high-risk breach has not been told to the people affected, so it can run from cron or monitoring.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from ledger.models import BreachRecord


class Command(BaseCommand):
    help = "List open breaches, their 72-hour deadline and what is still owed."

    def handle(self, *args, **opts):
        now = timezone.now()
        late = False
        open_rows = BreachRecord.objects.filter(closed_at__isnull=True).order_by("aware_at")
        for b in open_rows:
            owed = []
            if b.needs_ndpc():
                owed.append("tell the NDPC by %s%s" % (b.ndpc_due_at.isoformat(), " (OVERDUE)" if b.ndpc_overdue(now) else ""))
            if b.needs_people():
                owed.append("tell the people affected now")
            late = late or b.ndpc_overdue(now) or b.needs_people()
            self.stdout.write("#%d %s: %s" % (b.pk, b.title, "; ".join(owed) or "nothing owed, close it when done"))
        if not open_rows:
            self.stdout.write("No open breaches.")
        if late:
            raise SystemExit(1)
