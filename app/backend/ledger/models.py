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
from .reference import PLATFORM_CHOICES, STATE_CHOICES, TURNOVER_BAND_CHOICES


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kw):
        raise PermissionError("these records are append-only")

    def delete(self):
        raise PermissionError("these records are append-only")


class Workspace(models.Model):
    class TaxpayerType(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        COMPANY = "company", "Company"

    class Profile(models.TextChoices):
        """Who keeps these books. It only shapes what the screens show first. It never changes a tax figure or rule."""
        PERSONAL = "personal", "Salary and personal investments"
        FREELANCER = "freelancer", "Freelancer or remote worker"
        TRADER = "trader", "Trader or P2P merchant"
        BUSINESS = "business", "Small business"
        MULTICURRENCY = "multicurrency", "Business paid in several currencies"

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
    # e-invoicing: the supplier details NRS needs on every invoice, and the IDs from the NRS portal
    street = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=2, default="NG")
    business_email = models.CharField(max_length=254, blank=True)
    business_phone = models.CharField(max_length=30, blank=True)
    nrs_business_id = models.CharField(max_length=64, blank=True)   # NRS portal: My Account > API Integration
    nrs_service_id = models.CharField(max_length=8, blank=True)     # the 8-character middle part of the IRN template
    einvoicing_enabled = models.BooleanField(default=False)
    einvoice_provider = models.CharField(max_length=40, blank=True)  # the accredited access point provider chosen
    # The state (or FCT) where the person lived on 1 January: its tax office takes their return (NTAA 2025 s.3(2)(a), First Schedule).
    residence_state = models.CharField(max_length=2, choices=STATE_CHOICES, blank=True)
    # Turnover band, which sets when e-invoicing applies to a business (see ledger/reference.py).
    turnover_band = models.CharField(max_length=10, choices=TURNOVER_BAND_CHOICES, blank=True)
    profile = models.CharField(max_length=14, choices=Profile.choices, blank=True)  # display only; blank until the owner picks one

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
    platform = models.CharField(max_length=20, choices=PLATFORM_CHOICES, blank=True)  # which exchange, for its SEC status

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="account_name_unique_per_workspace")]


NEEDS_UNITS = ["buy", "sale", "p2p_sale", "swap", "reward", "gift_in", "gift_out"]
CONNECTED_KINDS = ["sale", "p2p_sale", "swap"]
CONNECTED_ERROR = "Only a sale or a swap can be marked as made with a connected person, and it needs the dollar market value at the time."
NFT_ROLE_ERROR = "Only an NFT (token category 5) can be marked as sold by its creator or by an investor."
FEE_VAT_ERROR = "The VAT shown inside a fee can't be more than the fee."
OFF_PLATFORM_KINDS = ["buy", "p2p_sale", "swap"]  # "sale" means sold on an exchange, so it is never off-platform
OFF_PLATFORM_ERROR = "Only a purchase, a P2P sale or a swap can be marked as made directly with a person."
NO_MARKET_VALUE_ERROR = "Only a reward with no dollar value can be marked as having no market price."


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
        GIFT_IN = "gift_in", "Received as a gift"
        GIFT_OUT = "gift_out", "Given away as a gift"

    class NftRole(models.TextChoices):
        CREATOR = "creator", "Creator (made the NFT)"
        INVESTOR = "investor", "Investor (bought it to hold or resell)"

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
    # Naira per US dollar as the person's own record shows it (a bank conversion slip, a P2P order). It is kept and shown
    # beside the official rate, and the gap between them is reported. Tax figures still use the official CBN (NFEM) rate,
    # because NRS Circular 2026/21 and Nigeria Tax Act 2025 s.20(4) name that rate.
    own_rate = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    # A trade made directly with another person, with no platform of any kind in between (wallet to wallet, a messaging
    # app, in person). NRS Circular 2026/21 para 8.2 calls this Category C: no one withholds tax, and the person reports it
    # on their own annual self-assessment return. Only a purchase, a P2P sale or a swap can be off-platform.
    off_platform = models.BooleanField(default=False)
    # A reward (an airdrop, say) with no active market, bid price or way to redeem it on the day it was received. Para 9.6(4):
    # nothing is taxed at receipt, its cost is nil, and the whole proceeds are taxed when it is sold. Para 9.6(5): the person
    # keeps a record of why it had no value, for six years.
    no_market_value = models.BooleanField(default=False)
    counter_asset = models.CharField(max_length=12, blank=True)  # swap: what was received
    counter_units = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    category = models.PositiveSmallIntegerField(default=1)  # token category 1-6 (circular para 5.0)
    # NFTs (category 5). Circular 2026/21 para 9.5(5): a creator's sale is business income; an investor's resale is a gain under
    # the general rules, with 1% WHT on the gross (table 7.1 items 12 and 13). Minting itself is not income (para 7.2.4).
    nft_role = models.CharField(max_length=8, choices=NftRole.choices, blank=True)
    # A sale or swap with a connected person (a relative, a company the person controls). Para 9.4(9): a loss on it is worked out on
    # the dollar market value at the time, not the price agreed. market_usd is that value.
    connected_person = models.BooleanField(default=False)
    market_usd = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    # The VAT the platform's own statement shows inside fee_usd (para 6.2(2), 7.5% under para 8.1). Neither the circular nor the
    # Act says whether a fee shown to a user includes VAT, so the app never works it out: it records only what a statement shows.
    fee_vat_usd = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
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
            models.CheckConstraint(condition=Q(own_rate__isnull=True) | Q(own_rate__gt=0), name="tx_own_rate_positive"),
            models.CheckConstraint(condition=~Q(kind="swap") | (Q(usd_amount__gt=0) & ~Q(counter_asset="") & Q(counter_units__gt=0)), name="tx_swap_has_value_and_counter_leg"),
            models.CheckConstraint(condition=~Q(kind__in=["sale", "p2p_sale"]) | Q(fiat_amount__gt=0), name="tx_sale_has_naira_proceeds"),
            models.CheckConstraint(condition=~Q(kind__in=["bank_in", "bank_out"]) | Q(fiat_amount__isnull=False), name="tx_bank_row_has_amount"),
            models.UniqueConstraint(fields=["workspace", "source", "source_ref"], condition=~Q(source_ref=""), name="tx_import_idempotent"),
            models.CheckConstraint(condition=Q(off_platform=False) | Q(kind__in=OFF_PLATFORM_KINDS), name="tx_off_platform_only_on_trades",
                                   violation_error_message=OFF_PLATFORM_ERROR),
            models.CheckConstraint(condition=Q(no_market_value=False) | (Q(kind="reward") & (Q(usd_amount__isnull=True) | Q(usd_amount=0))),
                                   name="tx_no_market_value_only_on_unvalued_rewards", violation_error_message=NO_MARKET_VALUE_ERROR),
            models.CheckConstraint(condition=Q(connected_person=False) | (Q(kind__in=CONNECTED_KINDS) & Q(market_usd__isnull=False) & Q(market_usd__gte=0)),
                                   name="tx_connected_needs_trade_and_market_value", violation_error_message=CONNECTED_ERROR),
            models.CheckConstraint(condition=Q(nft_role="") | Q(category=5), name="tx_nft_role_only_on_nfts", violation_error_message=NFT_ROLE_ERROR),
            models.CheckConstraint(condition=Q(fee_vat_usd__gte=0) & Q(fee_vat_usd__lte=F("fee_usd")), name="tx_fee_vat_within_fee",
                                   violation_error_message=FEE_VAT_ERROR),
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


# ── e-invoicing ──────────────────────────────────────────────────────────────────────────────────
# Five tables for the invoices themselves (Party, Item, Invoice, InvoiceLine, InvoicePayment) and two for
# the NRS connection through an accredited access point provider (EInvoiceRecord, OutboxJob).
# Field names follow what NRS asks for on an invoice, so sending one is a translation step, not a redesign.
# Once an invoice has gone to NRS it is evidence: it is never edited or deleted, only corrected by a
# credit note (380) or a debit note (384), as NRS requires.

VAT_CATEGORY_CHOICES = [("standard", "Standard rate"), ("zero_rated", "Zero-rated"), ("exempt", "Exempt"),
                        ("suspended", "VAT suspended")]  # NTA 2025 Thirteenth Schedule


class Party(models.Model):
    """A buyer. Business and government buyers need a TIN on a B2B or B2G tax invoice; consumers do not."""
    class Kind(models.TextChoices):
        BUSINESS = "business", "Business"
        GOVERNMENT = "government", "Government"
        CONSUMER = "consumer", "Consumer"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="parties")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.BUSINESS)
    name = models.CharField(max_length=200)
    tin = EncryptedTextField(blank=True, default="")  # encrypted at rest, like the workspace TIN
    email = models.CharField(max_length=254, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    street = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=2, default="NG")
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(condition=~Q(name=""), name="party_has_a_name"),
            models.CheckConstraint(condition=Q(kind="consumer") | ~Q(tin=""), name="party_business_or_government_has_tin"),
        ]


class Item(models.Model):
    """Something the business sells. The code is an HS code for goods or a service code, from NRS's lists."""
    class Kind(models.TextChoices):
        GOODS = "goods", "Goods"
        SERVICE = "service", "Service"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="items")
    kind = models.CharField(max_length=7, choices=Kind.choices, default=Kind.SERVICE)
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, blank=True)
    unit_price = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    vat_category = models.CharField(max_length=10, choices=VAT_CATEGORY_CHOICES, default="standard")
    archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(condition=~Q(name=""), name="item_has_a_name"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="item_price_nonneg"),
            models.UniqueConstraint(fields=["workspace", "name"], name="item_name_unique_per_workspace"),
        ]


SENT_STATUSES = ("sent", "stamped")


class Invoice(models.Model):
    class Type(models.TextChoices):
        INVOICE = "381", "Invoice"
        CREDIT_NOTE = "380", "Credit note"
        DEBIT_NOTE = "384", "Debit note"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        READY = "ready", "Ready to send"
        SENT = "sent", "Sent, waiting for NRS"
        STAMPED = "stamped", "Accepted and stamped by NRS"
        REJECTED = "rejected", "Rejected by NRS"

    class Payment(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PARTLY_PAID = "partly_paid", "Partly paid"
        PAID = "paid", "Paid"

    # once sent, only these may change: NRS's answer and the payment position
    MUTABLE_AFTER_SENDING = {"status", "payment_status"}

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="invoices")
    number = models.CharField(max_length=30)  # letters and digits only: it becomes the first part of the IRN
    type_code = models.CharField(max_length=3, choices=Type.choices, default=Type.INVOICE)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    buyer = models.ForeignKey(Party, null=True, blank=True, on_delete=models.PROTECT, related_name="invoices")  # empty for a B2C receipt
    corrects = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="corrections")
    issue_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="NGN")
    note = models.CharField(max_length=500, blank=True)
    net_total = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    vat_total = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    payable_total = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    payment_status = models.CharField(max_length=12, choices=Payment.choices, default=Payment.UNPAID)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issue_date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "number"], name="invoice_number_unique_per_workspace"),
            models.CheckConstraint(condition=~Q(number=""), name="invoice_has_a_number"),
            # a credit or debit note always points to the invoice it corrects; an invoice never does
            models.CheckConstraint(condition=Q(type_code="381", corrects__isnull=True) | (~Q(type_code="381") & Q(corrects__isnull=False)), name="invoice_correction_points_to_original"),
            models.CheckConstraint(condition=Q(net_total__gte=0, vat_total__gte=0, payable_total__gte=0), name="invoice_totals_nonneg"),
            models.CheckConstraint(condition=Q(due_date__isnull=True) | Q(due_date__gte=F("issue_date")), name="invoice_due_not_before_issue"),
            # maker-checker, as on the sign-off
            models.CheckConstraint(condition=Q(approved_by__isnull=True) | ~Q(approved_by=F("prepared_by")), name="invoice_approver_is_not_preparer"),
        ]

    @property
    def is_sent(self):
        return self.status in SENT_STATUSES

    def save(self, *args, **kwargs):
        if self.pk is not None:
            before = Invoice.objects.filter(pk=self.pk).first()
            if before is not None and before.is_sent:
                changed = {f.attname for f in self._meta.concrete_fields if getattr(before, f.attname) != getattr(self, f.attname)}
                if changed - self.MUTABLE_AFTER_SENDING:
                    raise PermissionError("This invoice has gone to NRS and can't be changed. Issue a credit or debit note instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if Invoice.objects.filter(pk=self.pk, status__in=SENT_STATUSES).exists():
            raise PermissionError("This invoice has gone to NRS and can't be deleted. Issue a credit note instead.")
        return super().delete(*args, **kwargs)


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    position = models.PositiveSmallIntegerField(default=1)
    item = models.ForeignKey(Item, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    description = models.CharField(max_length=300)
    code = models.CharField(max_length=20, blank=True)  # copied from the item, so a later catalogue change doesn't rewrite history
    quantity = models.DecimalField(max_digits=20, decimal_places=6)
    unit_price = models.DecimalField(max_digits=20, decimal_places=2)
    discount = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))
    vat_category = models.CharField(max_length=10, choices=VAT_CATEGORY_CHOICES, default="standard")
    net_amount = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="line_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0, discount__gte=0, net_amount__gte=0), name="line_amounts_nonneg"),
            models.CheckConstraint(condition=~Q(description=""), name="line_has_a_description"),
        ]

    def _guard(self):
        if Invoice.objects.filter(pk=self.invoice_id, status__in=SENT_STATUSES).exists():
            raise PermissionError("This invoice has gone to NRS and its lines can't be changed.")

    def save(self, *args, **kwargs):
        self._guard()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        self._guard()
        return super().delete(*args, **kwargs)


class InvoicePayment(models.Model):
    """Links an invoice to the bank credit that paid it, in full or in part. The service checks that a credit
    is never applied for more than its amount; the database checks the rest."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="invoice_payments")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    credit = models.ForeignKey(Transaction, on_delete=models.PROTECT, related_name="invoice_payments")
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="invoice_payment_positive"),
            models.UniqueConstraint(fields=["invoice", "credit"], name="invoice_payment_once_per_credit"),
        ]


class EInvoiceRecord(models.Model):
    """What came back from NRS, through the access point provider, for one invoice."""
    invoice = models.OneToOneField(Invoice, on_delete=models.PROTECT, related_name="einvoice")
    irn = models.CharField(max_length=60, unique=True)
    provider = models.CharField(max_length=40)
    csid = models.TextField(blank=True)       # NRS's cryptographic stamp
    qr_data = models.TextField(blank=True)    # what the QR code on the invoice encodes
    provider_ref = models.CharField(max_length=120, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    stamped_at = models.DateTimeField(null=True, blank=True)
    last_error = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=~Q(irn=""), name="einvoice_has_irn")]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            before = EInvoiceRecord.objects.filter(pk=self.pk).first()
            if before and before.stamped_at and (before.irn, before.csid, before.qr_data) != (self.irn, self.csid, self.qr_data):
                raise PermissionError("A stamped e-invoice record can't be changed.")
        super().save(*args, **kwargs)


class OutboxJob(models.Model):
    """Work waiting to go to the access point provider. A job is retried until it succeeds or gives up;
    its key (action + IRN) is unique, so a retry can never send the same thing twice."""
    class Action(models.TextChoices):
        VALIDATE = "validate", "Validate"
        SUBMIT = "submit", "Sign and send"
        UPDATE_PAYMENT = "update_payment", "Update payment status"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting"
        DONE = "done", "Done"
        FAILED = "failed", "Gave up"

    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="outbox")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="jobs")
    action = models.CharField(max_length=16, choices=Action.choices)
    key = models.CharField(max_length=120)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["status", "next_attempt_at"])]
        constraints = [models.UniqueConstraint(fields=["action", "key"], name="outbox_job_key_unique")]


class WhtReceipt(models.Model):
    """The receipt for tax a platform withheld on one disposal (the 1% in Circular 2026/21 para 8.1).

    Deduction of Tax at Source (Withholding) Regulations 2024, reg. 8: the deductor issues a receipt, and the person who suffered
    the deduction is credited for it even if the deductor has not yet paid it over (reg. 8(3)). The Third Schedule lists what a
    receipt shows; these fields follow it. The naira value is the token's value at the CBN rate on the withholding date (circular
    para 9.1.2 step 5(c)), and it is set against the final tax for the year (para 9.4(4))."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="wht_receipts")
    transaction = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name="wht_receipt")
    receipt_number = models.CharField(max_length=60)
    receipt_date = models.DateField()
    payer_name = models.CharField(max_length=200)          # the platform that withheld the tax
    payer_tin = EncryptedTextField(blank=True, default="")  # its tax ID, as the receipt shows it
    period = models.CharField(max_length=20, blank=True)    # the month the receipt covers, as written on it
    amount_ngn = models.DecimalField(max_digits=20, decimal_places=2)
    remitted_on = models.DateField(null=True, blank=True)   # date of remittance, if the receipt shows it
    kept_at = models.CharField(max_length=200, blank=True)  # where the person keeps the receipt (a folder, an email)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount_ngn__gt=0), name="wht_receipt_amount_positive"),
            models.CheckConstraint(condition=~Q(receipt_number="") & ~Q(payer_name=""), name="wht_receipt_has_number_and_payer"),
        ]
