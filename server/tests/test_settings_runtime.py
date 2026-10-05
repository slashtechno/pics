"""The runtime settings overlay: config values are the defaults, PUT /api/settings overrides them."""

from sqlalchemy.orm import sessionmaker

from pics.hub.settings.effective import effective


def test_defaults_come_from_the_config(hub):
    body = hub.get("/api/settings").json()
    assert body == {
        "website": "example.com",  # both from the hub_settings fixture
        "instagram": "@tester",
        "artist": "Tester",
        "trash_days": 14,
        "backups_keep": 7,
    }


def test_owner_only(hub, anon):
    assert anon.get("/api/settings").status_code == 401
    r = anon.put("/api/settings", json={"website": "", "instagram": "", "artist": "", "trash_days": 1, "backups_keep": 1})
    assert r.status_code == 401


def test_the_override_wins_and_config_fills_the_rest(hub):
    r = hub.put("/api/settings", json={"website": "mine.example", "instagram": "@new", "artist": "A", "trash_days": 3, "backups_keep": 2})
    assert r.status_code == 200 and r.json()["trash_days"] == 3
    sessions: sessionmaker = hub.app.state.sessions
    with sessions() as db:
        rt = effective(db, hub.app.state.settings)
    assert (rt.website, rt.instagram, rt.artist, rt.trash_days, rt.backups_keep) == ("mine.example", "@new", "A", 3, 2)
    # GET reflects it, and other read paths use the effective value, not the config
    assert hub.get("/api/settings").json() == {
        "website": "mine.example", "instagram": "@new", "artist": "A", "trash_days": 3, "backups_keep": 2
    }
    assert hub.get("/api/trash").json()["grace_days"] == 3


def test_an_empty_string_is_an_explicit_blank_not_a_reset(hub):
    hub.put("/api/settings", json={"website": "example.com", "instagram": "@new", "artist": "", "trash_days": 14, "backups_keep": 7})
    # the config says artist "Tester": a blank that was a reset would bring it back
    assert hub.get("/api/settings").json() == {
        "website": "example.com",
        "instagram": "@new",
        "artist": "",
        "trash_days": 14,
        "backups_keep": 7,
    }


def test_negative_values_are_refused(hub):
    r = hub.put("/api/settings", json={"website": "", "instagram": "", "artist": "", "trash_days": -1, "backups_keep": 0})
    assert r.status_code == 422
