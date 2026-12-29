"""Add made-up accountants, firms, requests and reviews to the demo database, after seed_demo.

    CEELEDGER_DB=/tmp/demo.sqlite3 python manage.py seed_marketplace_demo --username demo

Every accountant, firm, membership number and review here is invented for the preview. Membership numbers start with
"SAMPLE-" so nobody mistakes them for real ones. Refuses to run in production or when marketplace profiles already exist.
"""
import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from ledger.models import Membership, Workspace
from marketplace.models import AdvisorProfile, Credential, Engagement, Firm, Review

# name, headline, years, state, remote, services, client types, fee range, capacity, open clients, last seen (days), away
PEOPLE = [
    ("Adaora Nwosu", "Crypto and P2P records for traders and merchants", 9, "LA", True, ["crypto_p2p", "tax_advice", "tax_filing", "bookkeeping", "proof_of_funds"],
     ["trader", "freelancer", "personal"], (80000, 250000), 12, 4, 0, False, 0),
    ("Kunle Adebayo", "Year-end accounts and audit for growing companies", 16, "LA", False, ["audit", "year_end", "tax_advice", "vat_einvoicing"],
     ["business", "company"], (450000, 2500000), 6, 5, 0, False, 0),
    ("Halima Bello", "Bookkeeping and payroll for small businesses in the North", 7, "KD", True, ["bookkeeping", "payroll", "vat_einvoicing", "business_setup"],
     ["business", "freelancer"], (60000, 180000), 15, 3, 2, False, 1),
    ("Chinedu Okafor", "Tax returns and planning for salary earners and freelancers", 11, "FC", True, ["tax_filing", "tax_advice", "bookkeeping", "proof_of_funds"],
     ["personal", "freelancer"], (40000, 120000), 8, 8, 0, False, 1),
    ("Funmi Lawal", "E-invoicing and VAT set-up with NRS partners", 6, "OY", True, ["vat_einvoicing", "bookkeeping", "year_end"],
     ["business", "company"], (120000, 400000), 10, 2, 5, True, 2),
    ("Emeka Eze", "Multi-currency books for exporters and remote teams", 13, "RI", True, ["bookkeeping", "year_end", "payroll", "tax_advice"],
     ["business", "company", "freelancer"], (150000, 600000), 9, 7, 0, False, 3),
    ("Zainab Musa", "Starting out: bookkeeping for freelancers", 3, "KN", True, ["bookkeeping", "business_setup"],
     ["freelancer", "personal"], (25000, 70000), 10, 0, 1, False, 2),
]
FIRMS = [
    ("Lagoon Ledger Partners (sample)", "LA", "Lagos", "A made-up Lagos practice for the preview.", True),
    ("Sahel Books & Co (sample)", "KD", "Kaduna", "A made-up practice for the preview.", False),
    ("Delta Bridge Accountants (sample)", "RI", "Port Harcourt", "A made-up practice for the preview.", False),
    ("Ibadan Counting House (sample)", "OY", "Ibadan", "A made-up practice for the preview.", False),
]
FIRM_OF = [0, 0, 1, None, 3, 2, None]
CREDS = [
    [("ICAN", "ACA", 2017), ("CITN", "ACTI", 2019)],
    [("ICAN", "FCA", 2009), ("ICAEW", "ACA", 2012)],
    [("ANAN", "CNA", 2018)],
    [("ICAN", "ACA", 2014), ("CITN", "FCTI", 2016)],
    [("ANAN", "FCNA", 2019)],
    [("ICAN", "FCA", 2011), ("ACCA", "FCCA", 2010)],
    [("ANAN", "CNA", 2023)],
]
COMMENTS = [
    (5, "Sorted two years of Binance and bank records in a week and explained every figure."),
    (5, "Quick to reply and very patient with my questions."),
    (4, "Good work on the return. Took a little longer than promised."),
    (5, "Our year-end pack was ready before the deadline."),
    (3, "Knows the rules well, but I had to chase for updates."),
    (4, "Clear fees and no surprises."),
    (2, "Missed our first call and the draft needed several fixes."),
    (5, "Set up our payroll and PAYE properly. Highly organised."),
    (4, "Helpful on e-invoicing, though the partner set-up took time."),
]
CLIENT_FIRST = ["Tunde", "Ngozi", "Ibrahim", "Kemi", "Chiamaka", "Yusuf", "Bisi", "Obinna", "Aisha", "Segun", "Ifeanyi", "Hauwa"]
LAST = ["Bello", "Okeke", "Adeyemi", "Sani", "Uche", "Danjuma", "Ojo", "Nnamdi", "Lawal", "Ade"]


class Command(BaseCommand):
    help = "Add made-up accountants to the demo database (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")

    def handle(self, *args, username, **kw):
        if getattr(settings, "PROD", False) or settings.ENV == "production":
            raise CommandError("seed_marketplace_demo never runs in production.")
        if AdvisorProfile.objects.exists():
            raise CommandError("Marketplace profiles already exist. Use a fresh demo database.")
        U = get_user_model()
        demo = U.objects.get(username=username)
        rng = random.Random(11)
        now = timezone.now()
        with transaction.atomic():
            checker = U.objects.create_user("sample.checker", password=None, is_staff=False, first_name="Sample", last_name="Checker")
            firms = []
            for name, st, city, about, frc in FIRMS:
                f = Firm.objects.create(name=name, state=st, city=city, about=about, created_by=demo)
                if frc:
                    f.frc_register_number, f.frc_checked_at, f.frc_checked_by = "SAMPLE-FRC-0001", now - timedelta(days=40), checker
                    f.save()
                firms.append(f)
            clients = []
            for i in range(30):
                cu = U.objects.create_user("sample.client%d" % i, password=None, first_name=rng.choice(CLIENT_FIRST), last_name=rng.choice(LAST))
                w = Workspace.objects.create(name="Sample client %d" % (i + 1), profile=rng.choice(["personal", "freelancer", "trader", "business"]))
                Membership.objects.create(workspace=w, user=cu, role="owner")
                clients.append((w, cu))
            ci = 0
            for n, (name, head, yrs, st, remote, services, ctypes, fee, cap, open_n, seen, away, rev_slots) in enumerate(PEOPLE):
                first, last = name.split(" ", 1)
                u = U.objects.create_user("sample.%s" % first.lower(), password=None, first_name=first, last_name=last)
                fi = FIRM_OF[n]
                p = AdvisorProfile.objects.create(
                    user=u, firm=firms[fi] if fi is not None else None, display_name=name, headline=head, years_experience=yrs, state=st,
                    remote=remote, services=services, client_types=ctypes, fee_from_ngn=fee[0], fee_to_ngn=fee[1], capacity=cap,
                    away=away, away_until=(now.date() + timedelta(days=10)) if away else None, languages=["en"] + rng.sample(["yo", "ig", "ha", "pcm"], 1),
                    last_seen_at=now - timedelta(days=seen, hours=rng.randint(0, 5)), published=True, publish_consent_at=now - timedelta(days=60),
                    bio="%s is a made-up accountant for the Cee Ledger preview. %s." % (first, head))
                for body, title, year in CREDS[n]:
                    Credential.objects.create(profile=p, body=body, title=title, year_admitted=year, member_number="SAMPLE-%s-%03d" % (body, n),
                                              status="verified", checked_by=checker, checked_at=now - timedelta(days=rng.randint(5, 200)),
                                              check_note="Sample check for the preview")
                # past requests, so reply time has history; the newest accountant has too few to show one
                past = 0 if n == 6 else rng.randint(6, 14)
                for k in range(past):
                    w, cu = clients[ci % len(clients)]
                    ci += 1
                    made = now - timedelta(days=rng.randint(3, 85), hours=rng.randint(0, 23))
                    wait = timedelta(hours=rng.choice([0.5, 1, 2, 3, 5, 8, 20, 30]) * (3 if n == 4 else 1))
                    done = k < (rev_slots + 3)
                    e = Engagement.objects.create(workspace=w, requested_by=cu, advisor=p, service=rng.choice(services), share_consent_at=made,
                                                  access_ends=made.date() + timedelta(days=180), expires_at=made + timedelta(days=7),
                                                  status="completed" if done else "declined", responded_at=made + wait,
                                                  completed_at=(made + timedelta(days=20)) if done else None)
                    Engagement.objects.filter(pk=e.pk).update(created_at=made)
                    if done and k < len(COMMENTS) and n != 6:
                        rating, text = COMMENTS[(k + n) % len(COMMENTS)]
                        r = Review.objects.create(engagement=e, advisor=p, author=cu, rating=rating, comment=text,
                                                  communication=max(1, min(5, rating + rng.choice([-1, 0, 0, 1]))), expertise=rating,
                                                  value=max(1, min(5, rating + rng.choice([-1, 0]))))
                        Review.objects.filter(pk=r.pk).update(created_at=e.completed_at + timedelta(days=2))
                        if rating <= 3:
                            r.reply, r.reply_at = "Thank you for the honest feedback. We have changed how we send updates.", e.completed_at + timedelta(days=4)
                            r.save(update_fields=["reply", "reply_at"])
                for k in range(open_n):  # work in progress fills their places
                    w, cu = clients[ci % len(clients)]
                    ci += 1
                    Engagement.objects.create(workspace=w, requested_by=cu, advisor=p, service=rng.choice(services), share_consent_at=now,
                                              access_ends=now.date() + timedelta(days=150), expires_at=now + timedelta(days=7),
                                              status="accepted", responded_at=now - timedelta(days=k + 1))
            # the demo person's own books have one finished booking waiting for a review and one request waiting for an answer
            mine = [m.workspace for m in Membership.objects.filter(user=demo, role="owner").select_related("workspace")]
            if mine:
                w = next((x for x in mine if x.profile == "trader"), mine[0])
                adaora = AdvisorProfile.objects.get(display_name="Adaora Nwosu")
                Engagement.objects.create(workspace=w, requested_by=demo, advisor=adaora, service="crypto_p2p", share_consent_at=now - timedelta(days=50),
                                          access_ends=now.date() + timedelta(days=30), expires_at=now - timedelta(days=43), status="completed",
                                          responded_at=now - timedelta(days=50, hours=-2), completed_at=now - timedelta(days=6),
                                          message="Help me match my P2P sales to bank credits for 2026.")
                halima = AdvisorProfile.objects.get(display_name="Halima Bello")
                Engagement.objects.create(workspace=w, requested_by=demo, advisor=halima, service="bookkeeping", share_consent_at=now - timedelta(hours=5),
                                          access_ends=now.date() + timedelta(days=180), expires_at=now + timedelta(days=6, hours=19),
                                          message="Monthly bookkeeping from January, please.")
            # the demo person's own accountant profile (not published), with requests from made-up clients to answer
            me = AdvisorProfile.objects.create(user=demo, display_name="Demo Accountant", headline="Bookkeeping and tax for traders (sample)",
                                               years_experience=5, state="LA", remote=True, services=["bookkeeping", "crypto_p2p", "tax_filing"],
                                               client_types=["trader", "freelancer"], fee_from_ngn=50000, fee_to_ngn=150000, capacity=5, last_seen_at=now,
                                               languages=["en", "yo"], bio="A made-up profile so you can try the accountant side of the preview.")
            Credential.objects.create(profile=me, body="ICAN", title="ACA", member_number="SAMPLE-ICAN-900", year_admitted=2021, status="verified",
                                      checked_by=checker, checked_at=now - timedelta(days=30), check_note="Sample check for the preview")
            Credential.objects.create(profile=me, body="CITN", title="ACTI", member_number="SAMPLE-CITN-900", year_admitted=2023)
            for k in range(3):
                w, cu = clients[(ci + k) % len(clients)]
                status = "requested" if k < 2 else "accepted"
                Engagement.objects.create(workspace=w, requested_by=cu, advisor=me, service=["bookkeeping", "crypto_p2p", "bookkeeping"][k],
                                          share_consent_at=now - timedelta(hours=3 + k), access_ends=now.date() + timedelta(days=120),
                                          expires_at=now + timedelta(days=6), status=status,
                                          responded_at=(now - timedelta(days=2)) if status == "accepted" else None,
                                          message=["I trade USDT on two platforms and need my 2026 records in order.",
                                                   "Can you review my P2P history before I file?", ""][k])
        self.stdout.write(self.style.SUCCESS("Made-up accountants added: %d." % AdvisorProfile.objects.count()))
