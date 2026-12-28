"""The demo seeder fills only an empty development database, and its books open without errors."""
import pytest
from django.core.management import CommandError, call_command

from ledger import services
from ledger.models import NafemRate, Workspace


def test_seed_demo_makes_five_kinds_of_books(db):
    call_command("seed_demo", username="demo", password="a-long-demo-passphrase-1")
    names = set(Workspace.objects.values_list("profile", flat=True))
    assert names == {"freelancer", "trader", "business", "multicurrency", "personal"}
    assert set(NafemRate.objects.values_list("source", flat=True)) == {"Sample rate (made up for the preview)"}
    for w in Workspace.objects.all():
        services.review_items(w)
        services.gains_report(w)


def test_seed_demo_refuses_a_database_with_books(ws):
    with pytest.raises(CommandError):
        call_command("seed_demo")
