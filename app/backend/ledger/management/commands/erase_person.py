"""Erase a person's details after a request to delete their data (Nigeria Data Protection Act 2023, s.34).

Shows what it would do and changes nothing unless --yes is given. Books that tax law still requires us to keep
are kept; see ledger/retention.py for the reasoning.

    python manage.py erase_person --username adaeze --request 12          # show the plan
    python manage.py erase_person --username adaeze --request 12 --yes    # do it and close request 12
"""
import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from ledger import retention
from ledger.models import DataRequest


class Command(BaseCommand):
    help = "Erase what identifies a person, keep the books the tax duty covers, and close their erasure request."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--request", type=int, help="the erasure request this answers; it is closed with an explanation")
        parser.add_argument("--yes", action="store_true", help="carry out the erasure (without it, only the plan is shown)")

    def handle(self, *args, **opts):
        try:
            user = get_user_model().objects.get(username=opts["username"])
        except get_user_model().DoesNotExist:
            raise CommandError("No account with that username.")
        req = None
        if opts["request"] is not None:
            try:
                req = DataRequest.objects.get(pk=opts["request"], user=user)
            except DataRequest.DoesNotExist:
                raise CommandError("That request does not belong to this person.")
            if req.kind != DataRequest.Kind.ERASURE or req.status != DataRequest.Status.OPEN:
                raise CommandError("That is not an open erasure request.")
        if not opts["yes"]:
            self.stdout.write(json.dumps(retention.erasure_plan(user), indent=2))
            self.stdout.write("Nothing changed. Run again with --yes to erase.")
            return
        plan = retention.erase_person(user, req)
        self.stdout.write(json.dumps(plan, indent=2))
        self.stdout.write("Erased. The account is now %s." % plan["becomes"])
