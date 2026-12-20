"""Data model.

Rules the database enforces itself, so no code path can break them:
  * a sign-off can never be approved by the person who prepared it, and a locked sign-off must have
    an approver (CheckConstraints on SignOff)
  * a sale and a bank credit can each be linked once (OneToOne on Match)
  * rates, units and fiat amounts that must be positive are checked (CheckConstraints)
  * imported rows are idempotent per source (UniqueConstraint on source + source_ref)
Audit rows are append-only at the ORM level: save() refuses updates and delete() is refused.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from .crypto import EncryptedTextField


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kw):
        raise PermissionError("these records are append-only")

    def delete(self):
        raise PermissionError("these records are append-only")


class Workspace(models.Model):
    class TaxpayerType(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        COMPANY = "company", "Company"

    class Method(models.TextChoices):
        FIFO = "FIFO", "First in, first out"
        WAC = "WAC", "Weighted average cost"

    name = models.CharField(max_length=120)
    tax_id = EncryptedTextField(blank=True, default="")  # encrypted at rest; 40 characters at most (checked in the API)
    taxpayer_type = models.CharField(max_length=12, choices=TaxpayerType.choices, default=TaxpayerType.INDIVIDUAL)
    method = models.CharField(max_length=4, choices=Method.choices, default=Method.FIFO)
    # Para 9.3.3(3): the method cannot change after first use. Set when gains are first computed.
    method_locked_at = models.DateTimeField(null=True, blank=True)
    deduct_fees = models.BooleanField(default=False)  # circular 2026/21 is silent on fees: off until an accountant decides
    carry_back_days = models.PositiveSmallIntegerField(default=0)  # 0 = never guess a weekend or holiday rate
    first_dollar_year = models.PositiveSmallIntegerField(default=2026)  # no effective date in the circular: a setting
    other_income_ngn = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    rules_reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    rules_reviewed_at = models.DateTimeField(null=True, blank=True)
    # A legal hold stops the books being destroyed when their retention period ends (a tax audit, a dispute).
    legal_hold = models.BooleanField(default=False)
    legal_hold_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(legal_hold=False) | ~Q(legal_hold_reason=""), name="ws_legal_hold_has_reason"),
            models.CheckConstraint(condition=Q(carry_back_days__lte=7), name="ws_carry_back_max_7"),
            models.CheckConstraint(condition=Q(other_income_ngn__gte=0), name="ws_other_income_nonneg"),
        ]

    def __str__(self):
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ACCOUNTANT = "accountant", "Accountant"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=12, choices=Role.choices)
    access_ends = models.DateField(null=True, blank=True)
    revoked = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "user"], name="one_membership_per_user")]


class Invitation(models.Model):
    """An owner's offer of accountant access to one email address. It does nothing until the person it was sent to
    signs in with that verified address and accepts, so nobody can be given access to a workspace, or held to the
    accountant security rules, without agreeing."""
    class Status(models.TextChoices):
        PENDING = "pending", "Waiting"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="invitations")
    email = models.CharField(max_length=254)  # lower case
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    access_ends = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "email"], condition=Q(status="pending"), name="one_pending_invitation_per_email")]


class NafemRate(models.Model):
    """CBN/NAFEM naira per US dollar for one day. Global, not per workspace."""
    on = models.DateField(unique=True)
    naira_per_usd = models.DecimalField(max_digits=14, decimal_places=4)
    source = models.CharField(max_length=120)
    is_substitute = models.BooleanField(default=False)  # a stand-in such as a Quidax rate: must be disclosed in the pack

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(naira_per_usd__gt=0), name="rate_positive")]


class RateChange(models.Model):
    """Every load that adds or changes a NAFEM rate. Rates are shared by every workspace and feed every tax figure,
    so a change must leave a record of who made it, when, and what the value was before. Append-only."""
    on = models.DateField()
    old_rate = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)  # empty: the date was new
    new_rate = models.DecimalField(max_digits=14, decimal_places=4)
    old_source = models.CharField(max_length=120, blank=True)
    new_source = models.CharField(max_length=120)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    by_username = models.CharField(max_length=150)
    at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("rate changes are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("rate changes are append-only")


class Account(models.Model):
    class Kind(models.TextChoices):
        BANK = "bank", "Bank or wallet in naira"
        EXCHANGE = "exchange", "Exchange"
        WALLET = "wallet", "Crypto wallet"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="accounts")
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    opening_balance = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    opening_as_of = models.DateField(null=True, blank=True)
    archived = models.BooleanField(default=False)  # hidden from pickers; rows and history stay

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="account_name_unique_per_workspace")]


NEEDS_UNITS = ["buy", "sale", "p2p_sale", "swap", "reward"]


class Transaction(models.Model):
    class Kind(models.TextChoices):
        BUY = "buy", "Bought with naira"
        SALE = "sale", "Sold for naira on an exchange"
        P2P_SALE = "p2p_sale", "Sold for naira peer to peer"
        SWAP = "swap", "Swapped for another asset"
        REWARD = "reward", "Staking, mining or airdrop"
        BANK_IN = "bank_in", "Naira in"
        BANK_OUT = "bank_out", "Naira out"
        OWN_TRANSFER = "own_transfer", "Between your own accounts or wallets"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="transactions")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="transactions")
    occurred_on = models.DateField()
    kind = models.CharField(max_length=14, choices=Kind.choices)
    description = models.CharField(max_length=200, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    asset = models.CharField(max_length=12, blank=True)
    units = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)  # always positive; the kind gives direction
    fiat_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)  # naira: signed for bank rows, positive paid or received for trades
    usd_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)  # USD fair market value (swap, reward) or USD proceeds
    fee_usd = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    counter_asset = models.CharField(max_length=12, blank=True)  # swap: what was received
    counter_units = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    category = models.PositiveSmallIntegerField(default=1)  # token category 1-6 (circular para 5.0)
    label = models.CharField(max_length=60, blank=True)  # bank debit category chosen by a person
    source = models.CharField(max_length=40, blank=True)
    source_ref = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["occurred_on", "id"]
        indexes = [models.Index(fields=["workspace", "occurred_on"])]
        constraints = [
            models.CheckConstraint(condition=Q(category__gte=1, category__lte=6), name="tx_category_1_to_6"),
            models.CheckConstraint(condition=~Q(kind__in=NEEDS_UNITS) | Q(units__gt=0), name="tx_units_positive_for_trades"),
            models.CheckConstraint(condition=Q(fee_usd__gte=0), name="tx_fee_nonneg"),
            models.CheckConstraint(condition=~Q(kind="swap") | (Q(usd_amount__gt=0) & ~Q(counter_asset="") & Q(counter_units__gt=0)), name="tx_swap_has_value_and_counter_leg"),
            models.CheckConstraint(condition=~Q(kind__in=["sale", "p2p_sale"]) | Q(fiat_amount__gt=0), name="tx_sale_has_naira_proceeds"),
            models.CheckConstraint(condition=~Q(kind__in=["bank_in", "bank_out"]) | Q(fiat_amount__isnull=False), name="tx_bank_row_has_amount"),
            models.UniqueConstraint(fields=["workspace", "source", "source_ref"], condition=~Q(source_ref=""), name="tx_import_idempotent"),
        ]

    @property
    def tag(self):
        return "tx%d" % self.pk


class Match(models.Model):
    """A P2P sale linked to the bank credit it produced. Each side can be linked once."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="matches")
    sale = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name="match_as_sale")
    credit = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name="match_as_credit")
    difference = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))  # credit - sale, recorded when a person accepts it
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)
    batch = models.BooleanField(default=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=~Q(sale=F("credit")), name="match_two_different_rows")]


class Resolution(models.Model):
    """A person's decision about a flagged row: categorised, proceeds stayed on the exchange, and so on."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="resolutions")
    transaction = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name="resolution")
    note = models.CharField(max_length=200)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)


class BalanceStatement(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="statements")
    account = models.ForeignKey(Account, on_delete=models.CASCADE, related_name="statements")
    as_of = models.DateField()
    closing = models.DecimalField(max_digits=20, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["account", "as_of"], name="one_statement_per_account_day")]


class BreakReason(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="break_reasons")
    account = models.OneToOneField(Account, on_delete=models.CASCADE, related_name="break_reason")
    difference = models.DecimalField(max_digits=20, decimal_places=2)  # the difference this reason was written for
    reason = models.CharField(max_length=120)
    note = models.CharField(max_length=200, blank=True)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=~Q(difference=0), name="break_has_a_difference")]


class Attestation(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="attestations")
    account = models.OneToOneField(Account, on_delete=models.CASCADE, related_name="attestation")
    signature = models.CharField(max_length=64)  # taxengine.proof_signature at the time; a change makes it stale
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)


class SignOff(models.Model):
    workspace = models.OneToOneField(Workspace, on_delete=models.CASCADE, related_name="signoff")
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    prepared_at = models.DateTimeField(null=True, blank=True)
    prepared_fp = models.CharField(max_length=64, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_fp = models.CharField(max_length=64, blank=True)
    locked = models.BooleanField(default=False)

    class Meta:
        constraints = [
            # maker-checker, enforced by the database
            models.CheckConstraint(condition=Q(approved_by__isnull=True) | Q(prepared_by__isnull=False), name="approval_needs_a_preparer"),
            models.CheckConstraint(condition=Q(approved_by__isnull=True) | ~Q(approved_by=F("prepared_by")), name="approver_is_not_preparer"),
            models.CheckConstraint(condition=Q(locked=False) | Q(approved_by__isnull=False), name="locked_needs_an_approver"),
        ]


class AuditQuerySet(models.QuerySet):
    def update(self, **kw):
        raise PermissionError("audit entries are append-only")

    def delete(self):
        raise PermissionError("audit entries are append-only")


class AuditEntry(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="audit")
    seq = models.PositiveIntegerField()
    ts = models.CharField(max_length=40)  # the exact text that was hashed
    actor = models.CharField(max_length=150)
    action = models.CharField(max_length=200)
    detail = models.JSONField(default=dict)
    prev_hash = models.CharField(max_length=64)
    entry_hash = models.CharField(max_length=64)

    objects = AuditQuerySet.as_manager()

    class Meta:
        ordering = ["seq"]
        constraints = [models.UniqueConstraint(fields=["workspace", "seq"], name="audit_seq_unique_per_workspace")]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("audit entries are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("audit entries are append-only")


class AccountantNote(models.Model):
    """A working note. Only accountants on this workspace can read or write these; the owner never sees them."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="accountant_notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.CheckConstraint(condition=~Q(body=""), name="note_not_empty")]


class DataRequest(models.Model):
    """A person's request about their own personal data (access, correction, erasure and so on).
    Kept after the account is gone, so the username is copied here."""
    class Kind(models.TextChoices):
        ACCESS = "access", "Get a copy of my data"
        CORRECTION = "correction", "Correct my data"
        ERASURE = "erasure", "Delete my data"
        OBJECTION = "objection", "Object to how my data is used"
        RESTRICTION = "restriction", "Pause the use of my data"
        PORTABILITY = "portability", "Move my data to another service"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        DONE = "done", "Done"
        DECLINED = "declined", "Declined"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    username = models.CharField(max_length=150)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    detail = models.CharField(max_length=1000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    response = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # The date we aim to reply by (settings.DATA_REQUEST_REPLY_DAYS). The Act says "without undue delay" and
    # sets no number of days, so this is our own target, shown to the person and to staff.
    due_on = models.DateField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def save(self, *args, **kwargs):
        if self.due_on is None:
            from datetime import timedelta
            from django.utils import timezone
            self.due_on = timezone.localdate() + timedelta(days=settings.DATA_REQUEST_REPLY_DAYS)
        super().save(*args, **kwargs)

    @property
    def overdue(self):
        from django.utils import timezone
        return self.status == self.Status.OPEN and self.due_on is not None and timezone.localdate() > self.due_on


class BreachRecord(models.Model):
    """The record of personal data breaches that the Nigeria Data Protection Act s.40(8) requires, and the
    clock for s.40(2): tell the Commission within 72 hours of becoming aware of a breach that is likely to put
    people's rights at risk, and, under s.40(3), tell the people affected immediately when the risk is high.
    Kept for every breach, including those that did not need to be reported, with the reason."""
    class Risk(models.TextChoices):
        UNLIKELY = "unlikely", "Unlikely to put anyone's rights at risk"
        RISK = "risk", "Likely to put people's rights at risk"
        HIGH = "high", "Likely to put people's rights at high risk"

    title = models.CharField(max_length=160)
    aware_at = models.DateTimeField()  # when we became aware: the 72 hours run from here
    occurred_from = models.DateTimeField(null=True, blank=True)
    occurred_to = models.DateTimeField(null=True, blank=True)
    what_happened = models.TextField()
    data_categories = models.CharField(max_length=300, blank=True)
    people_affected = models.PositiveIntegerField(null=True, blank=True)  # approximate number
    risk = models.CharField(max_length=10, choices=Risk.choices)
    risk_reason = models.CharField(max_length=500, blank=True)  # why we judged the risk this way
    measures = models.TextField(blank=True)  # what we did to contain it and reduce harm
    ndpc_notified_at = models.DateTimeField(null=True, blank=True)
    ndpc_reference = models.CharField(max_length=80, blank=True)
    late_reason = models.CharField(max_length=500, blank=True)  # required if the Commission was told after 72 hours
    people_notified_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    NDPC_HOURS = 72

    class Meta:
        ordering = ["-aware_at"]
        constraints = [
            models.CheckConstraint(condition=Q(occurred_to__isnull=True) | Q(occurred_from__isnull=True) | Q(occurred_to__gte=F("occurred_from")), name="breach_period_in_order"),
            models.CheckConstraint(condition=Q(ndpc_notified_at__isnull=True) | Q(ndpc_notified_at__gte=F("aware_at")), name="breach_ndpc_after_awareness"),
            # a breach that is likely to put people at risk cannot be closed before the Commission is told
            models.CheckConstraint(condition=Q(closed_at__isnull=True) | Q(risk="unlikely") | Q(ndpc_notified_at__isnull=False), name="breach_reportable_closed_only_after_ndpc"),
            models.CheckConstraint(condition=Q(closed_at__isnull=True) | ~Q(risk="high") | Q(people_notified_at__isnull=False), name="breach_high_risk_closed_only_after_people_told"),
            models.CheckConstraint(condition=~Q(risk="unlikely") | ~Q(risk_reason=""), name="breach_unreported_needs_reason"),
        ]

    def __str__(self):
        return self.title

    @property
    def ndpc_due_at(self):
        from datetime import timedelta
        return self.aware_at + timedelta(hours=self.NDPC_HOURS)

    def needs_ndpc(self):
        return self.risk != self.Risk.UNLIKELY and self.ndpc_notified_at is None

    def needs_people(self):
        return self.risk == self.Risk.HIGH and self.people_notified_at is None

    def ndpc_overdue(self, now=None):
        from django.utils import timezone
        return self.needs_ndpc() and (now or timezone.now()) > self.ndpc_due_at

    def notified_late(self):
        return self.ndpc_notified_at is not None and self.ndpc_notified_at > self.ndpc_due_at


class Profile(models.Model):
    """Contact checks and second-factor state for one person. Secrets are encrypted at rest."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    email_verified_for = models.CharField(max_length=254, blank=True)  # the exact address that was verified
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone = EncryptedTextField(blank=True, default="")                  # E.164, e.g. +2348012345678
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    mfa_secret = EncryptedTextField(blank=True, default="")
    mfa_pending = EncryptedTextField(blank=True, default="")            # a secret that has been shown but not yet confirmed
    mfa_enabled_at = models.DateTimeField(null=True, blank=True)
    mfa_last_step = models.BigIntegerField(default=0)                   # the last 30-second step accepted: a code cannot be used twice
    recovery_hashes = models.JSONField(default=list)                    # HMACs of unused recovery codes
    password_changed_at = models.DateTimeField(null=True, blank=True)


class VerificationCode(models.Model):
    """A one-time code sent by email or text. Only an HMAC of the code is stored."""
    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        PHONE = "phone", "Phone"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    channel = models.CharField(max_length=5, choices=Channel.choices)
    target = EncryptedTextField()                                       # the address or number the code was sent to
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)               # also set when a code is voided

    class Meta:
        indexes = [models.Index(fields=["user", "channel", "-id"])]


class SecurityEvent(models.Model):
    """Sign-in and account-security history, shown to the person it belongs to. Pruned after
    settings.SECURITY_LOG_DAYS (12 months unless the company sets another period)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    username = models.CharField(max_length=150)
    kind = models.CharField(max_length=30)
    ip = models.GenericIPAddressField(null=True, blank=True)
    agent = models.CharField(max_length=160, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["user", "-id"])]
