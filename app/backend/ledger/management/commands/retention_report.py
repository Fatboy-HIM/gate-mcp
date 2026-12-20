"""List workspaces whose books have passed the tax retention period (Nigeria Tax Administration Act 2025,
s.31(5)), so a person can review and destroy them (Nigeria Data Protection Act 2023, s.24(1)(d)).

It never deletes anything. Run it monthly. --all lists every workspace with its date.
"""
import json

from django.core.management.base import BaseCommand

from ledger import retention
from ledger.models import Workspace


class Command(BaseCommand):
    help = "List workspaces whose books have passed their retention date and nobody is using."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="list every workspace, not only those due")

    def handle(self, *args, **opts):
        rows = [retention.retention_status(ws) for ws in Workspace.objects.order_by("pk")] if opts["all"] else retention.due_for_destruction()
        self.stdout.write(json.dumps(rows, indent=2))
        self.stdout.write("%d workspace(s) %s." % (len(rows), "listed" if opts["all"] else "due for review and destruction"))
