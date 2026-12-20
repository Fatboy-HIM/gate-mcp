"""How long records are kept, and how a person's details are erased.

Two laws pull in different directions, and this module is where they meet:

* The Nigeria Data Protection Act 2023 says personal data is kept no longer than needed (s.24(1)(d)) and gives
  people the right to have it erased (s.34(1)(d), s.34(2)). The Act itself has no express exception for records
  the law requires: s.34(2)(b) obliges erasure only where the controller has no other lawful basis to keep the
  data, and s.25(1)(b)(ii) makes compliance with a legal obligation such a basis. The NDPC's GAID 2025,
  Article 38(2)(b)(i), states the exception expressly: the right to be forgotten does not apply where keeping
  the data is needed to comply with a legal obligation.
* The Nigeria Tax Administration Act 2025, s.31(5), says books and records are kept for at least six years after
  the year of assessment they relate to.

So erasing a person removes everything that identifies them that we are free to remove (their name, email,
phone, second-factor secrets, sign-in history and one-time codes) and keeps the books, which belong to the
workspace and fall under the tax duty, until that duty ends. The audit trail keeps the username that was
recorded at the time, because each entry is hashed with it; it goes when the workspace is destroyed.

Nothing here deletes books on its own: `retention_report` lists what has reached the end of its period, and a
person decides.
"""
from datetime import date

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from . import audit
from .models import DataRequest, Invitation, Membership, Profile, SecurityEvent, VerificationCode, Workspace

# s.31(5): six years after the year of assessment. Which year of assessment a year's income falls in depends on
# the taxpayer and the basis period, so we take the later reading: income of year Y assessed in year Y+1, kept
# for six full years after that, to the end of Y+7.
TAX_RECORD_YEARS_AFTER_ASSESSMENT = 6


def last_record_year(ws):
    """The latest year the workspace's books relate to."""
    latest = ws.transactions.aggregate(m=Max("occurred_on"))["m"]
    return latest.year if latest else ws.created_at.year


def retention_until(ws):
    """The last day the workspace's books must be kept under the tax duty."""
    return date(last_record_year(ws) + 1 + TAX_RECORD_YEARS_AFTER_ASSESSMENT, 12, 31)


def retention_status(ws, today=None):
    today = today or timezone.localdate()
    until = retention_until(ws)
    active = Membership.objects.filter(workspace=ws, revoked=False, user__is_active=True).exists()
    if ws.legal_hold:
        state = "hold"
    elif today <= until:
        state = "keep"
    elif active:
        state = "in_use"  # past the tax period but still being used: keep while the account is open
    else:
        state = "due"     # past the period, nobody active, no hold: a person should review and destroy it
    return {"workspace": ws.pk, "name": ws.name, "retain_until": until.isoformat(), "state": state,
            "legal_hold_reason": ws.legal_hold_reason}


def due_for_destruction(today=None):
    return [s for s in (retention_status(ws, today) for ws in Workspace.objects.all()) if s["state"] == "due"]


def erased_name(user):
    return "erased-%d" % user.pk


def erasure_plan(user):
    """What erasing this person would do, without doing it."""
    memberships = list(Membership.objects.filter(user=user).select_related("workspace"))
    return {
        "username": user.get_username(),
        "becomes": erased_name(user),
        "security_events": SecurityEvent.objects.filter(user=user).count(),
        "one_time_codes": VerificationCode.objects.filter(user=user).count(),
        "pending_invitations_to_them": Invitation.objects.filter(email__iexact=user.email, status="pending").count() if user.email else 0,
        "workspaces_kept": [
            {"workspace": m.workspace.pk, "role": m.role, "retain_until": retention_until(m.workspace).isoformat(),
             "legal_hold": m.workspace.legal_hold}
            for m in memberships
        ],
    }


@transaction.atomic
def erase_person(user, request=None):
    """Erase what identifies `user`, keep the books the tax duty covers, and close `request` if one is given.
    Returns the plan that was carried out. Safe to run twice."""
    plan = erasure_plan(user)
    old_email = (user.email or "").strip().lower()
    new_name = erased_name(user)

    for m in Membership.objects.filter(user=user).select_related("workspace"):
        if not m.revoked:
            m.revoked = True
            m.save(update_fields=["revoked"])
        audit.append(m.workspace, "system", "A member's account was closed and their personal details erased",
                     {"member": new_name, "role": m.role, "books_kept_until": retention_until(m.workspace).isoformat()})

    if old_email:
        Invitation.objects.filter(email=old_email, status="pending").update(status="cancelled", decided_at=timezone.now())
        Invitation.objects.filter(email=old_email).update(email="erased@invalid")

    SecurityEvent.objects.filter(user=user).delete()
    VerificationCode.objects.filter(user=user).delete()
    Profile.objects.filter(user=user).update(
        email_verified_for="", email_verified_at=None, phone="", phone_verified_at=None, mfa_secret="", mfa_pending="",
        mfa_enabled_at=None, recovery_hashes=[],
    )
    DataRequest.objects.filter(user=user).update(username=new_name)

    user.username = new_name
    user.first_name = ""
    user.last_name = ""
    user.email = ""
    user.is_active = False
    user.is_staff = False
    user.is_superuser = False
    user.set_unusable_password()
    user.save()

    if request is not None:
        kept = plan["workspaces_kept"]
        note = ("We erased your name, email, phone number, sign-in history and security settings, and closed your account.")
        if kept:
            years = sorted({k["retain_until"] for k in kept})
            note += (" Tax law requires us to keep the books in your workspace until %s (Nigeria Tax Administration Act"
                     " 2025, s.31(5)), so we kept them and will delete them when that period ends." % years[-1])
        request.status = DataRequest.Status.DONE
        request.response = note[:1000]
        request.closed_at = timezone.now()
        request.username = new_name
        request.save()
    return plan


def find_user(username):
    return get_user_model().objects.get(username=username)
