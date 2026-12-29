"""Fill an EMPTY development database with made-up books for five kinds of customer, for demos and screen reviews.

    CEELEDGER_DB=/tmp/demo.sqlite3 python manage.py migrate
    CEELEDGER_DB=/tmp/demo.sqlite3 python manage.py seed_demo --username demo --password "a-long-demo-passphrase"

Every person, business, account, amount and exchange rate here is invented. The rates are labelled "Sample rate (made up)"
so nobody mistakes them for CBN figures. The command refuses to run in production or on a database that already has
workspaces, so it can never mix sample rows into real books.
"""
import random
from datetime import date, timedelta
from decimal import Decimal as D

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from ledger import audit, services
from ledger.models import Account, BalanceStatement, Match, Membership, NafemRate, Profile, Transaction, Workspace

SAMPLE_SOURCE = "Sample rate (made up for the preview)"
START, END = date(2026, 1, 2), date(2026, 12, 24)


def rate_on(day):
    """A smooth invented naira-per-dollar series between about 1,440 and 1,560."""
    n = (day - START).days
    return (D(1480) + D(n) * D("0.18") + D(int(18 * __import__("math").sin(n / 23)))).quantize(D("0.01"))


class Command(BaseCommand):
    help = "Create made-up demo books (development only, empty database only)."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")
        parser.add_argument("--password", default="")

    def handle(self, *args, username, password, **kw):
        if getattr(settings, "PROD", False) or settings.ENV == "production":
            raise CommandError("seed_demo never runs in production.")
        if Workspace.objects.exists():
            raise CommandError("This database already has workspaces. Use an empty development database.")
        self.rng = random.Random(7)
        with transaction.atomic():
            self.make_rates()
            me = self.person(username, password or "demo-passphrase-not-for-real-use", accountant=True)
            ifeoma = self.person("ifeoma.obi", "demo-passphrase-not-for-real-use-2")
            self.freelancer(me)
            self.trader(me)
            self.business(me)
            self.multicurrency(me)
            self.personal(ifeoma, me)
        self.stdout.write(self.style.SUCCESS("Made-up demo books created for %s." % username))

    # ── people ──
    def person(self, username, password, accountant=False):
        U = get_user_model()
        u = U.objects.create_user(username, email="%s@example.com" % username.replace(".", "-"), password=password)
        now = timezone.now()
        Profile.objects.update_or_create(user=u, defaults={
            "email_verified_for": u.email, "email_verified_at": now,
            # accountants need two-factor sign-in; a made-up secret lets the demo open without the setup screen
            "mfa_secret": "JBSWY3DPEHPK3PXP" if accountant else "", "mfa_enabled_at": now if accountant else None,
            "phone": "+2348000000000" if accountant else "", "phone_verified_at": now if accountant else None,
        })
        return u

    def make_rates(self):
        day = START
        while day <= END:
            if day.weekday() < 5:
                NafemRate.objects.create(on=day, naira_per_usd=rate_on(day), source=SAMPLE_SOURCE)
            day += timedelta(days=1)

    # ── helpers ──
    def ws(self, owner, name, profile, taxpayer="individual", **extra):
        w = Workspace.objects.create(name=name, profile=profile, taxpayer_type=taxpayer, **extra)
        Membership.objects.create(workspace=w, user=owner, role="owner")
        audit.append(w, owner, "Created the workspace", {"name": name})
        return w

    def acct(self, w, name, kind, opening="0", on=None, platform=""):
        return Account.objects.create(workspace=w, name=name, kind=kind, opening_balance=D(opening), opening_as_of=on, platform=platform)

    def tx(self, w, a, kind, on, **kw):
        return Transaction.objects.create(workspace=w, account=a, kind=kind, occurred_on=on, source="sample", **kw)

    def weekday(self, d):
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d

    def statement_to_match(self, a, as_of, adjust="0"):
        rows = a.transactions.filter(kind__in=["bank_in", "bank_out"], occurred_on__gte=a.opening_as_of, occurred_on__lte=as_of)
        closing = a.opening_balance + sum((t.fiat_amount for t in rows), D(0)) + D(adjust)
        BalanceStatement.objects.create(workspace=a.workspace, account=a, as_of=as_of, closing=closing)

    def p2p(self, w, owner, exch, bank, on, units, naira, ref, link=True, credit_naira=None, payer=""):
        sale = self.tx(w, exch, "p2p_sale", on, asset="USDT", units=D(units), fiat_amount=D(naira), reference=ref,
                       description="P2P sale %s" % ref, own_rate=(D(naira) / D(units)).quantize(D("0.0001")))
        credit = None
        if credit_naira is not None:
            credit = self.tx(w, bank, "bank_in", on, fiat_amount=D(credit_naira), reference="NIP/%s" % ref[-6:],
                             description="Transfer from %s" % (payer or "buyer"))
        if link and credit is not None:
            Match.objects.create(workspace=w, sale=sale, credit=credit, difference=credit.fiat_amount - sale.fiat_amount, by=owner)
        return sale, credit

    # ── 1. a freelancer paid in dollars and USDT ──
    def freelancer(self, me):
        w = self.ws(me, "Amaka Eze Design Studio", "freelancer", residence_state="LA", other_income_ngn=D("16800000.00"))
        kuda = self.acct(w, "Kuda (naira)", "bank", "420000.00", date(2026, 1, 1))
        busha = self.acct(w, "Busha wallet", "exchange", platform="busha")
        clients = ["Northwind Studio (UK)", "Bluebird Apps (US)", "Atlas Media (DE)"]
        extra = random.Random(11)
        for m in range(1, 13):
            on = self.weekday(date(2026, m, 6))
            usd = D(self.rng.choice([900, 1200, 1500, 1800]))
            own = (rate_on(on) - D(self.rng.randint(5, 25))).quantize(D("0.01"))
            self.tx(w, kuda, "bank_in", on, fiat_amount=(usd * own).quantize(D("0.01")), own_rate=own, reference="GREY-%04d" % m,
                    description="Client payment, %s, $%s converted" % (clients[m % 3], usd), label="Client income")
            self.tx(w, kuda, "bank_out", self.weekday(date(2026, m, 3)), fiat_amount=D("-85000.00"), description="Rent share, studio space", label="Rent")
            self.tx(w, kuda, "bank_out", self.weekday(date(2026, m, 12)), fiat_amount=D("-38500.00"), description="ADOBE *CREATIVE CLOUD",
                    label="Software" if m < 11 else "")
            self.tx(w, kuda, "bank_out", self.weekday(date(2026, m, 20)), fiat_amount=D("-25000.00"), description="Spectranet internet", label="Internet")
            # everyday spending that moves from month to month (its own random source, so the other sample books stay the same)
            self.tx(w, kuda, "bank_out", self.weekday(date(2026, m, 15)), fiat_amount=-D(extra.randint(18, 64) * 1000),
                    description="BOLT rides, month total", label="Transport")
        for m, d, amt, what, cat in [(2, 18, 340000, "Wacom drawing tablet", "Equipment"), (4, 22, 120000, "Laptop repair, Computer Village", "Equipment"),
                                     (7, 8, 212000, "Flight Lagos to Abuja, client workshop", "Travel"), (7, 9, 96000, "Hotel, Abuja, 2 nights", "Travel"),
                                     (9, 24, 150000, "Design course, online", "Training"), (12, 10, 75000, "Accountant, year-end review", "Professional fees")]:
            self.tx(w, kuda, "bank_out", self.weekday(date(2026, m, d)), fiat_amount=-D(amt), description=what, label=cat)
        # USDT kept from a client paid in crypto, then sold peer to peer
        for i, (m, d, units) in enumerate([(3, 10, "500"), (6, 11, "800"), (9, 9, "650"), (11, 17, "700")]):
            on = self.weekday(date(2026, m, d))
            bought = self.weekday(on - timedelta(days=20))
            self.tx(w, busha, "buy", bought, asset="USDT", units=D(units), fiat_amount=(D(units) * rate_on(bought)).quantize(D("0.01")),
                    reference="BSH-B%02d" % i, description="Bought USDT")
            naira = (D(units) * (rate_on(on) + D(12))).quantize(D("0.01"))
            self.p2p(w, me, busha, kuda, on, units, naira, "BSH-P2P-%04d" % (100 + i), link=i < 3, credit_naira=naira)
        self.statement_to_match(kuda, date(2026, 11, 30))
        return w

    # ── 2. a P2P merchant ──
    def trader(self, me):
        w = self.ws(me, "Tunde Bakare P2P Desk", "trader", residence_state="OY")
        opay = self.acct(w, "Opay", "bank", "1250000.00", date(2026, 9, 1))
        gtb = self.acct(w, "GTBank", "bank", "310000.00", date(2026, 9, 1))
        quidax = self.acct(w, "Quidax", "exchange", platform="quidax")
        binance = self.acct(w, "Binance P2P", "exchange", platform="binance")
        buyers = ["Chinedu Okeke", "Halima Musa", "Segun Adeyemi", "Blessing Udo", "Musa Ibrahim", "Ngozi Eze", "Yusuf Bello"]
        day, n = date(2026, 9, 2), 0
        while day < date(2026, 12, 20):
            day = self.weekday(day)
            src = quidax if n % 2 else binance
            units = D(self.rng.choice([150, 200, 250, 300, 400, 500]))
            self.tx(w, src, "buy", day, asset="USDT", units=units, fiat_amount=(units * (rate_on(day) - D(4))).quantize(D("0.01")),
                    reference="BUY-%04d" % n, description="Bought USDT")
            sale_day = self.weekday(day + timedelta(days=1))
            naira = (units * (rate_on(sale_day) + D(self.rng.randint(6, 18)))).quantize(D("0.01"))
            bank = opay if n % 3 else gtb
            buyer = buyers[n % len(buyers)]
            if n in (7, 19, 31):        # money never arrived where expected: left for review
                self.p2p(w, me, src, bank, sale_day, units, naira, "P2P-%05d" % (20000 + n), link=False, credit_naira=None)
            elif n in (11, 27):         # a buyer paid a little short: credit found, not yet linked
                self.p2p(w, me, src, bank, sale_day, units, naira, "P2P-%05d" % (20000 + n), link=False, credit_naira=naira - D(1500), payer=buyer)
            elif n == 23:               # someone other than the buyer paid: the bank may ask about it
                self.p2p(w, me, src, bank, sale_day, units, naira, "P2P-%05d" % (20000 + n), link=False, credit_naira=naira, payer="Lucky Ventures (third party)")
            else:
                self.p2p(w, me, src, bank, sale_day, units, naira, "P2P-%05d" % (20000 + n), credit_naira=naira, payer=buyer)
            if n % 5 == 4:
                self.tx(w, bank, "bank_out", self.weekday(sale_day + timedelta(days=1)), fiat_amount=-(naira * D("0.6")).quantize(D("0.01")),
                        description="Transfer to Quidax funding account", reference="FND-%04d" % n)
            day += timedelta(days=3)
            n += 1
        self.tx(w, opay, "bank_out", date(2026, 12, 15), fiat_amount=D("-150000.00"), description="POS withdrawal", reference="POS-1215")
        self.statement_to_match(opay, date(2026, 11, 30))
        self.statement_to_match(gtb, date(2026, 11, 30), adjust="-2650.00")  # bank charges missing from the import
        return w

    # ── 3. a small business with naira accounts only ──
    def business(self, me):
        w = self.ws(me, "Kemi's Kitchen Ltd", "business", taxpayer="company", residence_state="LA", turnover_band="emerging")
        gtb = self.acct(w, "GTBank current", "bank", "2150000.00", date(2026, 1, 1))
        pos = self.acct(w, "Moniepoint POS", "bank", "185000.00", date(2026, 1, 1))
        suppliers = [("Mile 12 Market produce", "Ingredients"), ("Ikeja Gas Ltd", "Cooking gas"), ("Kitchen staff salaries", "Salaries"),
                     ("Ikeja Electric", "Electricity"), ("Shop rent, Allen Avenue", "Rent")]
        for m in range(1, 13):
            for wk in range(4):
                on = self.weekday(date(2026, m, 3 + wk * 7))
                self.tx(w, pos, "bank_in", on, fiat_amount=D(self.rng.randint(780, 1250) * 1000), description="POS settlement week %d" % (wk + 1),
                        reference="MP-%02d%d" % (m, wk), label="Sales")
                self.tx(w, gtb, "bank_in", on, fiat_amount=D(self.rng.randint(120, 300) * 1000), description="Catering order transfer",
                        reference="GT-%02d%d" % (m, wk), label="Sales")
            for i, (who, cat) in enumerate(suppliers):
                on = self.weekday(date(2026, m, 5 + i * 4))
                amt = {"Salaries": 950000, "Rent": 400000}.get(cat, self.rng.randint(90, 320) * 1000)
                self.tx(w, gtb, "bank_out", on, fiat_amount=-D(amt), description=who, label=cat if m < 12 else "")
            self.tx(w, pos, "bank_out", self.weekday(date(2026, m, 26)), fiat_amount=-D(self.rng.randint(800, 1500) * 1000),
                    description="Sweep to GTBank", reference="SWP-%02d" % m, label="Transfer to own account")
        self.statement_to_match(gtb, date(2026, 11, 30))
        self.statement_to_match(pos, date(2026, 11, 30))
        return w

    # ── 4. a business paid in several currencies ──
    def multicurrency(self, me):
        w = self.ws(me, "Harbour Freight Ltd", "multicurrency", taxpayer="company", residence_state="RI", turnover_band="emerging")
        zenith = self.acct(w, "Zenith naira", "bank", "5400000.00", date(2026, 1, 1))
        for m in range(1, 13):
            for i, (cust, ccy, amt) in enumerate([("Maersk agency", "USD", 4200), ("Accra Traders", "GHS", 38000), ("Lomé Shipping", "EUR", 2600)]):
                on = self.weekday(date(2026, m, 8 + i * 6))
                if ccy == "USD":
                    own = (rate_on(on) - D(self.rng.randint(8, 30))).quantize(D("0.01"))
                    self.tx(w, zenith, "bank_in", on, fiat_amount=(D(amt) * own).quantize(D("0.01")), own_rate=own,
                            description="%s, US$%s invoice converted" % (cust, amt), reference="INV-%02d%d" % (m, i), label="Freight income")
                else:
                    self.tx(w, zenith, "bank_in", on, fiat_amount=D(self.rng.randint(2500, 6000) * 1000),
                            description="%s, %s invoice converted to naira" % (cust, ccy), reference="INV-%02d%d" % (m, i), label="Freight income")
            self.tx(w, zenith, "bank_out", self.weekday(date(2026, m, 25)), fiat_amount=D("-6800000.00"), description="Haulage subcontractors", label="Cost of sales")
            self.tx(w, zenith, "bank_out", self.weekday(date(2026, m, 27)), fiat_amount=D("-2100000.00"), description="Staff salaries", label="Salaries")
        self.statement_to_match(zenith, date(2026, 11, 30))
        return w

    # ── 5. a salaried person with investments, whose accountant is the demo user ──
    def personal(self, owner, accountant):
        w = self.ws(owner, "Ifeoma Obi", "personal", residence_state="EN", other_income_ngn=D("17400000.00"))
        Membership.objects.create(workspace=w, user=accountant, role="accountant", access_ends=date(2027, 4, 30))
        audit.append(w, owner, "%s accepted accountant access" % accountant.get_username(), {})
        access = self.acct(w, "Access Bank salary", "bank", "860000.00", date(2026, 1, 1))
        luno = self.acct(w, "Luno", "exchange", platform="luno")
        for m in range(1, 13):
            on = self.weekday(date(2026, m, 25))
            self.tx(w, access, "bank_in", on, fiat_amount=D("1450000.00"), description="Salary, Brightwave Telecoms", label="Salary", reference="SAL-%02d" % m)
            self.tx(w, access, "bank_out", self.weekday(date(2026, m, 2)), fiat_amount=D("-400000.00"), description="Rent, Independence Layout", label="Rent")
            self.tx(w, access, "bank_out", self.weekday(date(2026, m, 10)), fiat_amount=D("-150000.00"), description="Transfer to Luno", label="Investment")
        for m, units in [(2, "0.004"), (5, "0.003"), (8, "0.005")]:
            on = self.weekday(date(2026, m, 12))
            self.tx(w, luno, "buy", on, asset="BTC", units=D(units), fiat_amount=D("420000.00"), reference="LUNO-B%02d" % m, description="Bought BTC")
        on = self.weekday(date(2026, 10, 14))
        self.tx(w, luno, "sale", on, asset="BTC", units=D("0.005"), fiat_amount=D("690000.00"), usd_amount=(D("690000.00") / rate_on(on)).quantize(D("0.01")),
                reference="LUNO-S10", description="Sold BTC on Luno")
        self.statement_to_match(access, date(2026, 11, 30))
        try:
            services.prepare(w, owner, "owner")  # leaves the pack waiting for the accountant's approval
        except services.Refused:
            pass
        return w
