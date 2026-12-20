"""Delete sign-in and security history older than settings.SECURITY_LOG_DAYS (run daily from cron).

The notice tells people this history is kept for 12 months (the default), so this command is what keeps that
promise. Expired and used one-time codes are removed at the same time.
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from ledger.models import SecurityEvent, VerificationCode


class Command(BaseCommand):
    help = "Delete security events older than the retention period and one-time codes older than a day."

    def handle(self, *args, **opts):
        now = timezone.now()
        a, _ = SecurityEvent.objects.filter(at__lt=now - timedelta(days=settings.SECURITY_LOG_DAYS)).delete()
        b, _ = VerificationCode.objects.filter(created_at__lt=now - timedelta(days=1)).delete()
        self.stdout.write("Deleted %d security events and %d old codes (keeping %d days)." % (a, b, settings.SECURITY_LOG_DAYS))
