"""Accountant marketplace: firms, public accountant profiles, checked qualifications, booking requests and reviews.

Rules the database enforces itself:
  * one review per finished booking (OneToOne on Review.engagement), with a rating from 1 to 5
  * one open request at a time from a workspace to the same accountant
  * a fee range is never upside down, and capacity is between 1 and 200 open clients
Nothing here takes payments. Fees are agreed and paid between the client and the accountant (Ceetrine, 29 Dec 2026:
free listing at launch, no commission).
"""
from django.conf import settings
from django.db import models
from django.db.models import F, Q

from ledger.crypto import EncryptedTextField
from ledger.reference import STATE_CHOICES

from .reference import BODIES


class Firm(models.Model):
    name = models.CharField(max_length=120)
    state = models.CharField(max_length=2, choices=STATE_CHOICES, blank=True)
    city = models.CharField(max_length=80, blank=True)
    website = models.URLField(blank=True)
    about = models.CharField(max_length=600, blank=True)
    # The FRC National Audit and Assurance Firms Register (live since 1 April 2026). Staff check the listing by hand.
    frc_register_number = models.CharField(max_length=60, blank=True)
    frc_checked_at = models.DateTimeField(null=True, blank=True)
    frc_checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class AdvisorProfile(models.Model):
    """An accountant's public profile. Hidden until they publish it with a box they tick themselves (NDPA 2023 s.26(7)(a):
    consent is affirmative, never pre-selected), and unpublishing is one press (s.35(2))."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="advisor_profile")
    firm = models.ForeignKey(Firm, null=True, blank=True, on_delete=models.SET_NULL, related_name="advisors")
    display_name = models.CharField(max_length=80)
    headline = models.CharField(max_length=120, blank=True)
    bio = models.CharField(max_length=1200, blank=True)
    years_experience = models.PositiveSmallIntegerField(default=0)
    state = models.CharField(max_length=2, choices=STATE_CHOICES, blank=True)
    remote = models.BooleanField(default=True)
    languages = models.JSONField(default=list)      # codes from reference.LANGUAGES
    services = models.JSONField(default=list)       # codes from reference.SERVICES
    client_types = models.JSONField(default=list)   # codes from reference.CLIENT_TYPES
    fee_from_ngn = models.PositiveIntegerField(null=True, blank=True)  # a typical engagement, so clients can compare
    fee_to_ngn = models.PositiveIntegerField(null=True, blank=True)
    capacity = models.PositiveSmallIntegerField(default=10)  # how many open clients at once before "booked to capacity"
    away = models.BooleanField(default=False)
    away_until = models.DateField(null=True, blank=True)
    published = models.BooleanField(default=False)
    publish_consent_at = models.DateTimeField(null=True, blank=True)
    show_activity = models.BooleanField(default=True)  # "Active today" / "Active this week"; the accountant can turn it off
    last_seen_at = models.DateTimeField(null=True, blank=True)  # updated, at most every few minutes, while they use the app
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gte=1) & Q(capacity__lte=200), name="advisor_capacity_1_200"),
            models.CheckConstraint(condition=Q(fee_from_ngn__isnull=True) | Q(fee_to_ngn__isnull=True) | Q(fee_to_ngn__gte=F("fee_from_ngn")),
                                   name="advisor_fee_range_ordered"),
            models.CheckConstraint(condition=Q(published=False) | Q(publish_consent_at__isnull=False), name="advisor_published_needs_consent"),
        ]

    def __str__(self):
        return self.display_name


class Credential(models.Model):
    """A professional membership the accountant claims. It shows on the profile only once staff have checked it with the body,
    and only until a year after that check."""
    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for a check"
        VERIFIED = "verified", "Checked"
        REJECTED = "rejected", "Could not be confirmed"

    profile = models.ForeignKey(AdvisorProfile, on_delete=models.CASCADE, related_name="credentials")
    body = models.CharField(max_length=10, choices=BODIES)
    other_body_name = models.CharField(max_length=80, blank=True)
    title = models.CharField(max_length=10, blank=True)
    member_number = models.CharField(max_length=40)
    year_admitted = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    checked_at = models.DateTimeField(null=True, blank=True)
    check_note = models.CharField(max_length=300, blank=True)  # how it was checked (for example "ICAN members' register, by email")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["profile", "body", "member_number"], name="one_credential_per_number"),
            models.CheckConstraint(condition=~Q(status="verified") | Q(checked_at__isnull=False, checked_by__isnull=False), name="verified_credential_has_checker"),
        ]


class Engagement(models.Model):
    """A client's request to an accountant, and the work that follows if the accountant accepts.

    The client agrees, with a box they tick, to share their books if the request is accepted. On acceptance the accountant
    gets accountant access to that one workspace until the date the client chose. No money passes through Cee Ledger."""
    class Status(models.TextChoices):
        REQUESTED = "requested", "Waiting for the accountant"
        ACCEPTED = "accepted", "In progress"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "No reply in time"
        COMPLETED = "completed", "Finished"

    workspace = models.ForeignKey("ledger.Workspace", on_delete=models.CASCADE, related_name="engagements")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    advisor = models.ForeignKey(AdvisorProfile, on_delete=models.CASCADE, related_name="engagements")
    service = models.CharField(max_length=20)
    message = EncryptedTextField(blank=True, default="")  # the client's note; it can describe their money, so it is encrypted
    share_consent_at = models.DateTimeField()
    access_ends = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)
    decline_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)  # first answer (accept or decline); response time is measured to it
    expires_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "advisor"], condition=Q(status__in=["requested", "accepted"]), name="one_open_engagement_per_pair"),
        ]
        indexes = [models.Index(fields=["advisor", "created_at"])]


class Review(models.Model):
    """A client's review of one finished engagement. Only the client who booked can write it, once.
    Negative reviews stay up; staff hide a review only when it breaks a written rule, and the reason is kept
    (FCCPC draft Consumer Protection Regulations 2026, reg. 18(5): no suppressing reviews)."""
    class Status(models.TextChoices):
        PUBLISHED = "published", "Published"
        HIDDEN = "hidden", "Hidden for breaking a review rule"

    engagement = models.OneToOneField(Engagement, on_delete=models.CASCADE, related_name="review")
    advisor = models.ForeignKey(AdvisorProfile, on_delete=models.CASCADE, related_name="reviews")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    rating = models.PositiveSmallIntegerField()
    communication = models.PositiveSmallIntegerField(null=True, blank=True)
    expertise = models.PositiveSmallIntegerField(null=True, blank=True)
    value = models.PositiveSmallIntegerField(null=True, blank=True)
    comment = models.CharField(max_length=1000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PUBLISHED)
    hidden_reason = models.CharField(max_length=200, blank=True)
    hidden_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reply = models.CharField(max_length=1000, blank=True)
    reply_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(rating__gte=1) & Q(rating__lte=5), name="review_rating_1_5"),
            models.CheckConstraint(condition=Q(communication__isnull=True) | (Q(communication__gte=1) & Q(communication__lte=5)), name="review_comm_1_5"),
            models.CheckConstraint(condition=Q(expertise__isnull=True) | (Q(expertise__gte=1) & Q(expertise__lte=5)), name="review_expertise_1_5"),
            models.CheckConstraint(condition=Q(value__isnull=True) | (Q(value__gte=1) & Q(value__lte=5)), name="review_value_1_5"),
            models.CheckConstraint(condition=Q(status="published") | ~Q(hidden_reason=""), name="hidden_review_has_reason"),
        ]


class ReviewReport(models.Model):
    """Anyone signed in can report a review they think is fake or breaks the rules (notice and action)."""
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="reports")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    reason = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["review", "reported_by"], name="one_report_per_person")]
