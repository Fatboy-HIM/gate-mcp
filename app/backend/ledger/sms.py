"""Text-message sending, behind one function so a provider can be plugged in without touching the callers.

CEELEDGER_SMS_BACKEND:
  disabled  (production default) refuses to send. Phone verification then says so plainly.
  console   (development default) writes the message to the log so a developer can read the code. Not allowed in production.
  memory    keeps messages in `OUTBOX`, for tests.

No real provider is connected yet. To add one, write a function that takes (to, text) and raises SmsError on failure,
register it in BACKENDS, and name it in the privacy notice as a processor of phone numbers.
"""
import logging

from django.conf import settings

log = logging.getLogger("ceeledger.sms")
OUTBOX = []


class SmsError(Exception):
    pass


def _disabled(to, text):
    raise SmsError("Text messages are not set up on this server yet.")


def _console(to, text):
    log.warning("SMS to %s: %s", to, text)


def _memory(to, text):
    OUTBOX.append((to, text))


BACKENDS = {"disabled": _disabled, "console": _console, "memory": _memory}


def send_sms(to, text):
    try:
        fn = BACKENDS[settings.SMS_BACKEND]
    except KeyError:
        raise SmsError("Text messages are not set up on this server yet.") from None
    fn(to, text)
