"""Who the books are for (display only): the owner sets it, nothing else reads it for tax."""
from ledger import services


def test_owner_sets_the_profile_and_it_shows_everywhere(ws, users, api):
    ws.refresh_from_db()
    before = services.current_fingerprint(ws)
    r = api(users[0]).patch("/api/workspaces/%d/" % ws.pk, {"profile": "freelancer"}, format="json")
    assert r.status_code == 200 and r.json()["profile"] == "freelancer"
    assert api(users[0]).get("/api/auth/me/").json()["workspaces"][0]["profile"] == "freelancer"
    ws.refresh_from_db()
    assert services.current_fingerprint(ws) == before  # the books, and so any approval, are untouched


def test_profile_must_be_one_of_the_list(ws, users, api):
    assert api(users[0]).patch("/api/workspaces/%d/" % ws.pk, {"profile": "astronaut"}, format="json").status_code == 400


def test_accountant_cannot_change_the_profile(ws, users, api):
    assert api(users[1]).patch("/api/workspaces/%d/" % ws.pk, {"profile": "business"}, format="json").status_code == 403


def test_new_workspace_can_start_with_a_profile(users, api):
    r = api(users[2]).post("/api/workspaces/", {"name": "Kemi's Kitchen", "profile": "business"}, format="json")
    assert r.status_code == 201 and r.json()["profile"] == "business"
