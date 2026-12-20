"""Load a small set of invented books so a test deployment has something to look at.

For a throwaway demo only. It refuses to run unless CEELEDGER_ALLOW_DEMO=1, does nothing if any user exists, and creates
two users: an owner and an accountant. Passwords come from CEELEDGER_DEMO_PASSWORD (or are made up and printed once).
"""
import os
import secrets
from datetime import date, timedelta
from decimal import Decimal as D

import pyotp
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from ledger.models import Account, Membership, NafemRate, Profile, Transaction, Workspace


class Command(BaseCommand):
    help = "Create invented demo data (needs CEELEDGER_ALLOW_DEMO=1)."

    def handle(self, *args, **opts):
        if os.environ.get("CEELEDGER_ALLOW_DEMO") != "1":
            raise CommandError("Set CEELEDGER_ALLOW_DEMO=1 to load demo data. Never do this where real records are kept.")
        U = get_user_model()
        if U.objects.exists():
            self.stdout.write("Users already exist; demo data not loaded.")
            return
        pw_owner = os.environ.get("CEELEDGER_DEMO_PASSWORD") or secrets.token_urlsafe(12) + "-A1"
        pw_acct = os.environ.get("CEELEDGER_DEMO_PASSWORD") or secrets.token_urlsafe(12) + "-B2"
        j = U.objects.create_user("jessie", "jessie@example.com", pw_owner)
        a = U.objects.create_user("adaeze", "adaeze@example.com", pw_acct)
        ws = Workspace.objects.create(name="Jessie I.", other_income_ngn=D("2400000"))
        Membership.objects.create(workspace=ws, user=j, role="owner")
        Membership.objects.create(workspace=ws, user=a, role="accountant")

        d, r = date(2026, 1, 1), D("1450")
        while d <= date(2026, 12, 31):
            NafemRate.objects.create(on=d, naira_per_usd=r.quantize(D("0.0001")), source="Invented demo rates")
            r += D("1.1")
            d += timedelta(days=1)

        op = Account.objects.create(workspace=ws, name="Opay", kind="bank", opening_balance=D("470000"), opening_as_of=date(2026, 1, 1))
        gt = Account.objects.create(workspace=ws, name="GTBank", kind="bank", opening_balance=D("433000"), opening_as_of=date(2026, 1, 1))
        bn = Account.objects.create(workspace=ws, name="Binance", kind="exchange")

        def mk(acc, kind, on, **kw):
            Transaction.objects.create(workspace=ws, account=acc, kind=kind, occurred_on=date.fromisoformat(on), **kw)

        mk(bn, "buy", "2026-01-05", asset="BTC", units=D("0.02"), fiat_amount=D("2000000"), description="Bought BTC")
        mk(bn, "buy", "2026-02-10", asset="USDT", units=D("1000"), usd_amount=D("1000"), fiat_amount=D("1500000"), description="Bought USDT")
        mk(bn, "reward", "2026-03-15", asset="ETH", units=D("0.05"), usd_amount=D("150"), description="Staking reward")
        mk(bn, "swap", "2026-04-02", asset="BTC", units=D("0.005"), usd_amount=D("300"), counter_asset="SOL", counter_units=D("2"), description="BTC to SOL")
        mk(bn, "sale", "2026-06-05", asset="BTC", units=D("0.01"), fiat_amount=D("1970000"), description="Sold BTC")
        mk(bn, "p2p_sale", "2026-11-08", asset="USDT", units=D("300"), fiat_amount=D("546000"), reference="BY-3310", own_rate=D("1820"))
        mk(bn, "p2p_sale", "2026-11-01", asset="USDT", units=D("220"), fiat_amount=D("398640"), reference="B41092")
        mk(bn, "p2p_sale", "2026-10-29", asset="USDT", units=D("180"), fiat_amount=D("329220"), reference="B40990")
        mk(gt, "bank_in", "2026-11-08", fiat_amount=D("546000"), description="NIP credit Chinedu")
        mk(gt, "bank_in", "2026-11-01", fiat_amount=D("399000"), description="NIP credit")
        mk(op, "bank_out", "2026-10-29", fiat_amount=D("-75000"), description="Debit with no narration")
        mk(op, "bank_out", "2026-11-02", fiat_amount=D("-15000"), label="Business expense", description="Data subscription")
        mk(op, "bank_in", "2026-11-03", fiat_amount=D("272250"), description="Transfer in")
        mk(op, "own_transfer", "2026-11-05", fiat_amount=D("-100000"), description="To GTBank")

        # Email, phone and authenticator are marked done so the demo opens straight onto the books.
        # The accountant still signs in with a code, from this secret.
        now = timezone.now()
        secret = pyotp.random_base32()
        for u in (j, a):
            p, _ = Profile.objects.get_or_create(user=u)
            p.email_verified_at, p.email_verified_for = now, u.email.lower()
            if u is a:
                p.phone, p.phone_verified_at = "+2348012345678", now
                p.mfa_secret, p.mfa_enabled_at = secret, now
            p.save()
        uri = pyotp.TOTP(secret).provisioning_uri(name="adaeze", issuer_name="Cee Ledger demo")
        self.stdout.write("DEMO LOGINS (shown once)\n  owner:      jessie / %s\n  accountant: adaeze / %s\n  accountant authenticator secret: %s\n  (or add this to an authenticator app: %s)" % (pw_owner, pw_acct, secret, uri))
