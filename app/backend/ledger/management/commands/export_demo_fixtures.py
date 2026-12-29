"""Record what the API answers for the made-up demo books, so the web app's preview build can run with no server.

    CEELEDGER_DB=/tmp/demo.sqlite3 python manage.py export_demo_fixtures --username demo --out ../frontend/src/demo/fixtures.json

Run it after seed_demo, on the same development database. It signs in as the demo user inside this process (no network),
calls every read endpoint the screens use for each workspace, and writes {"METHOD path": response} to --out. The preview
build (npm run build:preview) serves those answers back. Refuses to run in production.
"""
import io
import json
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.test import Client

from ledger.models import Membership

SAMPLE_CSV = """Trans Date,Value Date,Reference,Description,Debit,Credit,Balance
02-12-2026,02-12-2026,MP-1201,POS settlement week 1,,512000.00,
03-12-2026,03-12-2026,GT-1202,Catering order transfer - Mrs Adeleke,,245000.00,
04-12-2026,04-12-2026,CHG-1204,SMS alert charges,150.00,,
05-12-2026,05-12-2026,SUP-1205,Mile 12 Market produce,186500.00,,
08-12-2026,08-12-2026,GT-1208,Catering order transfer - Lagoon Events,,390000.00,
09-12-2026,09-12-2026,ELE-1209,Ikeja Electric prepaid,64000.00,,
"""


class Command(BaseCommand):
    help = "Write the demo API answers to a JSON file for the preview build (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")
        parser.add_argument("--out", required=True)

    def handle(self, *args, username, out, **kw):
        if settings.ENV == "production":
            raise CommandError("export_demo_fixtures never runs in production.")
        user = get_user_model().objects.get(username=username)
        c = Client()
        c.force_login(user)
        s = c.session
        s["fresh_at"] = s["last_seen"] = s["login_at"] = int(time.time())
        s.save()
        data = {}

        def get(path):
            r = c.get("/api" + path)
            if r.status_code == 200:
                data["GET " + path] = r.json()
            return r

        for p in ["/auth/me/", "/security/", "/reference/", "/rates/summary/", "/privacy/requests/", "/privacy/data-locations/"]:
            get(p)
        # the accountant marketplace (made-up accountants from seed_marketplace_demo)
        for p in ["/marketplace/options/", "/marketplace/advisors/", "/marketplace/me/", "/marketplace/me/requests/"]:
            get(p)
        for a in data.get("GET /marketplace/advisors/", {}).get("results", []):
            get("/marketplace/advisors/%d/" % a["id"])
            if a.get("firm"):
                get("/marketplace/firms/%d/" % a["firm"]["id"])
        me = (data.get("GET /marketplace/me/") or {}).get("profile")
        if me:
            get("/marketplace/advisors/%d/" % me["id"])
        for m in Membership.objects.filter(user=user, revoked=False).select_related("workspace"):
            w = "/workspaces/%d" % m.workspace_id
            for p in ["/", "/review/", "/accounts/", "/balance-proof/", "/filing-checklist/?year=2026", "/filing-checklist/?year=2027",
                      "/wht/", "/rates/", "/gains/", "/audit/", "/team/", "/invitations/", "/debit-suggestions/", "/accountant/",
                      "/accountant/notes/", "/transactions/", "/summary/", "/summary/?year=2026", "/summary/?year=2025",
                      "/marketplace/requests/"]:
                get(w + p)
            review = data.get("GET %s/review/" % w, {"items": []})["items"]
            for item in review:
                if item.get("type") == "sale" and item.get("tx"):
                    get("%s/sales/%d/credits/" % (w, item["tx"]))
                    get("%s/sales/%d/credits/?all=1" % (w, item["tx"]))
            if m.role == "owner":
                bank = next((a for a in data.get("GET %s/accounts/" % w, []) if a["kind"] == "bank"), None)
                if bank is not None:
                    f = io.BytesIO(SAMPLE_CSV.encode())
                    f.name = "statement.csv"
                    r = c.post("/api%s/statement-import/" % w, {"file": f, "account": bank["id"]})
                    if r.status_code == 200:
                        data["POST %s/statement-import/" % w] = r.json()
        with open(out, "w") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        self.stdout.write(self.style.SUCCESS("Wrote %d answers to %s" % (len(data), out)))
