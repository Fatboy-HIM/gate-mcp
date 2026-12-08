"""Encryption at rest for the few fields that are worth hiding from a database dump:
phone numbers, authenticator secrets and tax IDs.

Fernet (AES-128-CBC with HMAC-SHA256, from the `cryptography` package) does the work.
Keys come from CEELEDGER_FIELD_KEYS: a comma separated list of urlsafe base64 32-byte keys.
The first key encrypts; every key can decrypt, so a key can be rotated by adding a new one at the front.

An encrypted column cannot be searched or sorted in SQL. That is the price, and none of these fields need it.
"""
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

PREFIX = "enc1:"


def _fernet():
    keys = getattr(settings, "FIELD_ENCRYPTION_KEYS", None)
    if not keys:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEYS is empty")
    return MultiFernet([Fernet(k) for k in keys])


def encrypt(text):
    return PREFIX + _fernet().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt(stored):
    try:
        return _fernet().decrypt(stored[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        raise ImproperlyConfigured("An encrypted value could not be read. Check CEELEDGER_FIELD_KEYS: the key it was written with is missing.") from None


class EncryptedTextField(models.TextField):
    """Stores text as `enc1:<token>`. Empty strings stay empty. A value without the prefix is read as plain text,
    so a column can be switched over without a data migration; it is encrypted the next time the row is saved."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "" or str(value).startswith(PREFIX):
            return value
        return encrypt(str(value))

    def from_db_value(self, value, expression, connection):
        if value is None or not value.startswith(PREFIX):
            return value
        return decrypt(value)
