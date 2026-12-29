"""Marketplace rules: what a profile shows, how matches are ranked, and what happens to a booking request.

Every figure a client sees is worked out from what happened in the app, never typed in by the accountant:
  * status: Away (their switch), Inactive (no sign-in for 30 days), Booked to capacity (open clients >= their limit),
    Few slots left, or Available
  * response time: the median time to first answer (accept or decline) on requests made in the last 90 days, shown once
    there are 5; a request left unanswered until it expired counts as answered at its expiry, so ignoring requests
    makes the figure worse, not invisible (the same idea as Airbnb's response rate)
  * rating: the average of published reviews from finished bookings, shown once there are 3 (as QuickBooks' directory does)
Ranking explains itself: each match comes with the reasons it was placed where it is. Nobody can pay for placement.
"""
import statistics
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from ledger import audit
from ledger.models import Membership
from ledger.services import Refused

from .models import AdvisorProfile, Credential, Engagement, Review, ReviewReport
from .reference import (CLIENT_TYPE_LABEL, CREDENTIAL_VALID_DAYS, LANGUAGE_LABEL, SERVICE_LABEL, TITLES, service_requirement)

REQUEST_DAYS = 7            # an accountant has this long to answer a request
RESPONSE_WINDOW_DAYS = 90
MIN_REQUESTS_FOR_TIME = 5
MIN_REVIEWS_FOR_RATING = 3
INACTIVE_DAYS = 30
REVIEW_WINDOW_DAYS = 90     # a client can review up to 90 days after the work is marked finished
MAX_OPEN_REQUESTS_PER_WORKSPACE = 5
SEEN_EVERY = timedelta(minutes=5)


# ── what a profile shows ──
def live_credentials(profile, now=None):
    now = now or timezone.now()
    cutoff = now - timedelta(days=CREDENTIAL_VALID_DAYS)
    return [c for c in profile.credentials.all() if c.status == "verified" and c.checked_at and c.checked_at >= cutoff]


def frc_firm_checked(profile, now=None):
    now = now or timezone.now()
    f = profile.firm
    return bool(f and f.frc_register_number and f.frc_checked_at and f.frc_checked_at >= now - timedelta(days=CREDENTIAL_VALID_DAYS))


def can_offer(profile, code, creds=None, now=None):
    """Whether a service may be listed on this profile, given what has been checked."""
    if code not in SERVICE_LABEL or code not in (profile.services or []):
        return False
    need = service_requirement(code)
    creds = live_credentials(profile, now) if creds is None else creds
    if need == "frc_firm":
        return frc_firm_checked(profile, now)
    if need == "tax_agent":
        return any(c.body in ("CITN", "TAX_AGENT") for c in creds)
    return True


def open_clients(profile):
    return profile.engagements.filter(status="accepted").count()


def availability(profile, now=None, open_count=None):
    now = now or timezone.now()
    if profile.away and (profile.away_until is None or profile.away_until >= now.date()):
        return "away"
    seen = profile.last_seen_at
    if seen is None or seen < now - timedelta(days=INACTIVE_DAYS):
        return "inactive"
    n = open_clients(profile) if open_count is None else open_count
    if n >= profile.capacity:
        return "booked"
    if profile.capacity - n <= max(1, profile.capacity // 5):
        return "few_slots"
    return "available"


AVAILABILITY_LABEL = {"available": "Available for booking", "few_slots": "Few slots left", "booked": "Booked to capacity",
                      "away": "Away", "inactive": "Inactive"}


def activity(profile, now=None):
    """A coarse sign of recent use, never a live online dot (NDPA 2023 s.24(1)(c): no more than the purpose needs)."""
    if not profile.show_activity or profile.last_seen_at is None:
        return None
    now = now or timezone.now()
    age = now - profile.last_seen_at
    if age <= timedelta(days=1):
        return "Active today"
    if age <= timedelta(days=7):
        return "Active this week"
    return None


def response_stats(profile, now=None):
    now = now or timezone.now()
    since = now - timedelta(days=RESPONSE_WINDOW_DAYS)
    waits, quick, total = [], 0, 0
    for e in profile.engagements.filter(created_at__gte=since).exclude(status="withdrawn", responded_at__isnull=True):
        if e.responded_at:
            answered = e.responded_at
        elif e.expires_at <= now:
            answered = e.expires_at   # never answered: counts as the full wait
        else:
            continue                  # still open and within time: not counted yet
        total += 1
        wait = (answered - e.created_at).total_seconds() / 3600
        waits.append(wait)
        if e.responded_at and wait <= 48:
            quick += 1
    if total < MIN_REQUESTS_FOR_TIME:
        return {"requests": total, "median_hours": None, "within_48h_pct": None, "label": "Not enough requests yet"}
    med = statistics.median(waits)
    return {"requests": total, "median_hours": round(med, 1), "within_48h_pct": round(100 * quick / total),
            "label": _reply_label(med)}


def _reply_label(hours):
    if hours <= 1:
        return "Usually replies within an hour"
    if hours <= 4:
        return "Usually replies within a few hours"
    if hours <= 24:
        return "Usually replies within a day"
    if hours <= 72:
        return "Usually replies within 3 days"
    return "Often slow to reply"


def rating_stats(profile):
    rs = [r for r in profile.reviews.all() if r.status == "published"]
    out = {"count": len(rs), "average": None, "communication": None, "expertise": None, "value": None}
    if len(rs) >= MIN_REVIEWS_FOR_RATING:
        out["average"] = round(sum(r.rating for r in rs) / len(rs), 1)
        for k in ("communication", "expertise", "value"):
            vals = [getattr(r, k) for r in rs if getattr(r, k)]
            out[k] = round(sum(vals) / len(vals), 1) if len(vals) >= MIN_REVIEWS_FOR_RATING else None
    return out


def listed(profile, now=None):
    """A profile appears in search only when published with at least one checked qualification."""
    return profile.published and bool(live_credentials(profile, now))


# ── matching ──
def search(*, service=None, client_type=None, state=None, remote=None, language=None, max_fee=None, q=None, now=None):
    now = now or timezone.now()
    base = (AdvisorProfile.objects.filter(published=True).select_related("firm").prefetch_related("credentials", "reviews"))
    out = []
    for p in base:
        creds = live_credentials(p, now)
        if not creds:
            continue
        status = availability(p, now)
        if status == "inactive":
            continue  # 30 days without signing in: left out of search until they come back
        offered = [s for s in p.services if can_offer(p, s, creds, now)]
        if service and service not in offered:
            continue
        if q:
            hay = " ".join([p.display_name, p.headline, p.firm.name if p.firm else ""]).lower()
            if q.lower() not in hay:
                continue
        if state and not (p.state == state or (remote is not False and p.remote)):
            continue
        if remote is True and not p.remote and p.state != state:
            continue
        if language and language not in (p.languages or []):
            continue
        if max_fee is not None and p.fee_from_ngn is not None and p.fee_from_ngn > max_fee:
            continue
        score, why = _score(p, status, service, client_type, state, creds, now)
        out.append((score, p, status, why, creds, offered))
    out.sort(key=lambda t: (-t[0], t[1].display_name))
    return out


def _score(p, status, service, client_type, state, creds, now):
    """A plain points system, so every placement can be explained. Weights: fit first, then whether they can take you on,
    then how they have treated past clients."""
    score, why = 0.0, []
    if service:
        score += 30
        why.append("Offers %s" % SERVICE_LABEL[service].lower())
    if client_type:
        if client_type in (p.client_types or []):
            score += 20
            why.append("Works with clients like you (%s)" % CLIENT_TYPE_LABEL.get(client_type, client_type).lower())
    if state:
        if p.state == state:
            score += 10
            why.append("Based in your state")
        elif p.remote:
            score += 4
            why.append("Works remotely")
    score += {"available": 15, "few_slots": 8, "away": -10, "booked": -20}.get(status, 0)
    if status == "available":
        why.append("Taking new clients")
    elif status == "few_slots":
        why.append("A few slots left")
    rs = response_stats(p, now)
    if rs["median_hours"] is not None:
        score += max(0.0, 10 - rs["median_hours"] / 7.2)  # 10 points for an instant reply, 0 at three days
        if rs["median_hours"] <= 24:
            why.append(rs["label"])
    rt = rating_stats(p)
    if rt["average"] is not None:
        # Shrink towards 3.5 with 5 imaginary reviews, so 3 glowing reviews do not beat 40 good ones.
        n = rt["count"]
        bayes = (rt["average"] * n + 3.5 * 5) / (n + 5)
        score += (bayes - 3) * 5
        why.append("Rated %.1f from %d reviews" % (rt["average"], n))
    score += min(len(creds), 3) * 2
    return round(score, 2), why[:4]


# ── the accountant's own profile ──
def touch(user):
    p = getattr(user, "advisor_profile", None)
    if p and (p.last_seen_at is None or timezone.now() - p.last_seen_at > SEEN_EVERY):
        AdvisorProfile.objects.filter(pk=p.pk).update(last_seen_at=timezone.now())


def publish(profile, consent):
    if consent is not True:
        raise Refused("Tick the box to agree that your profile, firm and checked qualifications are shown to people looking for an accountant.", "invalid")
    if not profile.services:
        raise Refused("Choose at least one service before you publish.", "invalid")
    profile.published, profile.publish_consent_at = True, timezone.now()
    profile.save(update_fields=["published", "publish_consent_at"])


def unpublish(profile):
    profile.published = False
    profile.save(update_fields=["published"])


def add_credential(profile, body, member_number, title="", year_admitted=None, other_body_name=""):
    allowed = TITLES.get(body)
    if allowed is None:
        raise Refused("Choose a professional body from the list.", "invalid")
    title = (title or "").strip().upper()
    if title not in allowed:
        raise Refused("%s does not award the title %s." % (body, title or "(none)"), "invalid")
    number = (member_number or "").strip()
    if not 2 <= len(number) <= 40:
        raise Refused("Enter your membership number as the body issued it.", "invalid")
    if body == "OTHER" and not other_body_name.strip():
        raise Refused("Name the professional body.", "invalid")
    try:
        return Credential.objects.create(profile=profile, body=body, member_number=number, title=title,
                                         year_admitted=year_admitted, other_body_name=other_body_name.strip()[:80])
    except IntegrityError:
        raise Refused("That membership number is already on your profile.", "invalid")


def check_credential(staff, cred, verified, note):
    if not staff.is_staff:
        raise Refused("Only Cee Ledger staff check qualifications.", "role")
    if not (note or "").strip():
        raise Refused("Say how it was checked, for example which register or who confirmed it.", "invalid")
    cred.status = "verified" if verified else "rejected"
    cred.checked_by, cred.checked_at, cred.check_note = staff, timezone.now(), note.strip()[:300]
    cred.save()
    return cred


# ── booking requests ──
def request_engagement(ws, user, advisor_id, service, message, share_consent, access_ends, now=None):
    now = now or timezone.now()
    p = AdvisorProfile.objects.filter(pk=advisor_id).select_related("firm").prefetch_related("credentials").first()
    if p is None or not listed(p, now):
        raise Refused("That accountant is not taking requests through Cee Ledger.", "gone")
    if p.user_id == user.pk:
        raise Refused("You cannot book yourself.", "invalid")
    if not can_offer(p, service, now=now):
        raise Refused("This accountant does not offer that service here.", "invalid")
    if share_consent is not True:
        raise Refused("Tick the box to agree to share these books with the accountant if they accept.", "invalid")
    if access_ends is None or access_ends <= now.date() or access_ends > now.date() + timedelta(days=730):
        raise Refused("Choose when their access ends: a date in the next two years.", "invalid")
    status = availability(p, now)
    if status in ("away", "inactive", "booked"):
        raise Refused("%s is not taking new clients right now (%s)." % (p.display_name, AVAILABILITY_LABEL[status].lower()), "blocked")
    if Membership.objects.filter(workspace=ws, user=p.user, revoked=False).exists():
        raise Refused("%s already has access to these books." % p.display_name, "invalid")
    if Engagement.objects.filter(workspace=ws, status="requested").count() >= MAX_OPEN_REQUESTS_PER_WORKSPACE:
        raise Refused("You have %d requests waiting. Withdraw one before sending another." % MAX_OPEN_REQUESTS_PER_WORKSPACE, "too_many")
    try:
        with transaction.atomic():
            e = Engagement.objects.create(workspace=ws, requested_by=user, advisor=p, service=service, message=(message or "")[:1000],
                                          share_consent_at=now, access_ends=access_ends, expires_at=now + timedelta(days=REQUEST_DAYS))
            audit.append(ws, user, "Asked %s for help (%s)" % (p.display_name, SERVICE_LABEL[service].lower()),
                         {"engagement": e.pk, "access_ends": access_ends})
    except IntegrityError:
        raise Refused("You already have an open request with %s." % p.display_name, "invalid")
    return e


def expire_old(now=None):
    now = now or timezone.now()
    return Engagement.objects.filter(status="requested", expires_at__lte=now).update(status="expired")


def _advisor_engagement(user, eid):
    expire_old()
    e = Engagement.objects.select_related("advisor", "workspace").filter(pk=eid, advisor__user=user).first()
    if e is None:
        raise Refused("That request is not yours.", "gone")
    return e


def accept(user, eid, now=None):
    now = now or timezone.now()
    e = _advisor_engagement(user, eid)
    if e.status != "requested":
        raise Refused("That request is no longer open.", "gone")
    if e.access_ends < now.date():
        raise Refused("The access period the client chose has already ended.", "gone")
    if open_clients(e.advisor) >= e.advisor.capacity:
        raise Refused("You are at your limit of %d open clients. Raise it, or finish one first." % e.advisor.capacity, "blocked")
    m = Membership.objects.filter(workspace=e.workspace, user=user).first()
    if m and m.role == "owner":
        raise Refused("You own these books.", "invalid")
    with transaction.atomic():
        if m:
            m.revoked, m.access_ends, m.role = False, e.access_ends, "accountant"
            m.save()
        else:
            Membership.objects.create(workspace=e.workspace, user=user, role="accountant", access_ends=e.access_ends)
        e.status, e.responded_at = "accepted", now
        e.save(update_fields=["status", "responded_at"])
        audit.append(e.workspace, user, "%s accepted the request and now has accountant access" % e.advisor.display_name,
                     {"engagement": e.pk, "access_ends": e.access_ends})
    return e


def decline(user, eid, reason="", now=None):
    now = now or timezone.now()
    e = _advisor_engagement(user, eid)
    if e.status != "requested":
        raise Refused("That request is no longer open.", "gone")
    e.status, e.responded_at, e.decline_reason = "declined", now, (reason or "")[:200]
    e.save(update_fields=["status", "responded_at", "decline_reason"])
    audit.append(e.workspace, user, "%s declined the request" % e.advisor.display_name, {"engagement": e.pk})
    return e


def withdraw(ws, user, eid):
    expire_old()
    e = Engagement.objects.filter(workspace=ws, pk=eid, status="requested").first()
    if e is None:
        raise Refused("That request is no longer open.", "gone")
    e.status = "withdrawn"
    e.save(update_fields=["status"])
    audit.append(ws, user, "Withdrew a request to %s" % e.advisor.display_name, {"engagement": e.pk})
    return e


def complete(ws, user, eid, end_access=True, now=None):
    """The client marks the work finished. That opens the review, and by default ends the accountant's access now."""
    now = now or timezone.now()
    e = Engagement.objects.select_related("advisor").filter(workspace=ws, pk=eid, status="accepted").first()
    if e is None:
        raise Refused("Only work in progress can be marked finished.", "gone")
    with transaction.atomic():
        e.status, e.completed_at = "completed", now
        e.save(update_fields=["status", "completed_at"])
        if end_access:
            Membership.objects.filter(workspace=ws, user=e.advisor.user, role="accountant").update(revoked=True)
        audit.append(ws, user, "Marked the work with %s finished%s" % (e.advisor.display_name, " and ended their access" if end_access else ""),
                     {"engagement": e.pk})
    return e


def advisor_complete(user, eid, now=None):
    """The accountant says the work is done. It frees a slot; the client can still review."""
    now = now or timezone.now()
    e = _advisor_engagement(user, eid)
    if e.status != "accepted":
        raise Refused("Only work in progress can be marked finished.", "gone")
    e.status, e.completed_at = "completed", now
    e.save(update_fields=["status", "completed_at"])
    audit.append(e.workspace, user, "%s marked the work finished" % e.advisor.display_name, {"engagement": e.pk})
    return e


# ── reviews ──
def _score_field(v, name, required):
    if v is None and not required:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 5:
        raise Refused("%s must be a whole number from 1 to 5." % name, "invalid")
    return v


def write_review(ws, user, eid, rating, comment="", communication=None, expertise=None, value=None, now=None):
    now = now or timezone.now()
    e = Engagement.objects.select_related("advisor").filter(workspace=ws, pk=eid).first()
    if e is None or e.status != "completed":
        raise Refused("You can review an accountant once the work is marked finished.", "not_started")
    if e.requested_by_id != user.pk:
        raise Refused("Only the person who booked can review.", "role")
    if e.completed_at < now - timedelta(days=REVIEW_WINDOW_DAYS):
        raise Refused("Reviews close %d days after the work is finished." % REVIEW_WINDOW_DAYS, "gone")
    if hasattr(e, "review"):
        raise Refused("You have already reviewed this work.", "invalid")
    r = Review.objects.create(engagement=e, advisor=e.advisor, author=user, rating=_score_field(rating, "Rating", True),
                              communication=_score_field(communication, "Communication", False),
                              expertise=_score_field(expertise, "Expertise", False), value=_score_field(value, "Value for money", False),
                              comment=(comment or "").strip()[:1000])
    return r


def reply_to_review(user, rid, text):
    r = Review.objects.filter(pk=rid, advisor__user=user).first()
    if r is None:
        raise Refused("That review is not about you.", "gone")
    text = (text or "").strip()
    if not text:
        raise Refused("Write a reply.", "invalid")
    r.reply, r.reply_at = text[:1000], timezone.now()
    r.save(update_fields=["reply", "reply_at"])
    return r


def report_review(user, rid, reason):
    r = Review.objects.filter(pk=rid, status="published").first()
    if r is None:
        raise Refused("That review is not shown.", "gone")
    if not (reason or "").strip():
        raise Refused("Say what is wrong with the review.", "invalid")
    try:
        return ReviewReport.objects.create(review=r, reported_by=user, reason=reason.strip()[:300])
    except IntegrityError:
        raise Refused("You have already reported this review.", "invalid")


def hide_review(staff, rid, reason):
    if not staff.is_staff:
        raise Refused("Only Cee Ledger staff can hide a review.", "role")
    if not (reason or "").strip():
        raise Refused("Name the review rule it breaks.", "invalid")
    r = Review.objects.get(pk=rid)
    r.status, r.hidden_reason, r.hidden_by = "hidden", reason.strip()[:200], staff
    r.save(update_fields=["status", "hidden_reason", "hidden_by"])
    ReviewReport.objects.filter(review=r, resolved_at__isnull=True).update(resolved_at=timezone.now())
    return r


def reviewer_name(user):
    """First name and the first letter of the surname, never the full name or email (NDPA 2023 s.24(1)(c))."""
    first = (user.first_name or "").strip()
    last = (user.last_name or "").strip()
    if first:
        return first + (" %s." % last[0].upper() if last else "")
    return "A Cee Ledger client"


def language_names(codes):
    return [LANGUAGE_LABEL.get(c, c) for c in codes or []]
