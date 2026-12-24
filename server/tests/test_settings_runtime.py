"""The runtime settings overlay: config values are the defaults, PUT /api/settings overrides them."""

from sqlalchemy.orm import sessionmaker

from pics.hub.settings.effective import effective

CONFIG_LINKS = [  # both from the hub_settings fixture
    {"text": "example.com", "url": "https://example.com", "watermark": True},
    {"text": "@tester", "url": "https://instagram.com/tester", "watermark": True},
]
OTHER_LINKS = [{"text": "mine.example", "url": "", "watermark": False}]


def put(hub, **changes):
    body = {"links": [], "artist": "", "trash_days": 14, "backups_keep": 7, **changes}
    return hub.put("/api/settings", json=body)


def test_defaults_come_from_the_config(hub):
    assert hub.get("/api/settings").json() == {
        "links": CONFIG_LINKS,
        "artist": "Tester",
        "trash_days": 14,
        "backups_keep": 7,
    }


def test_the_override_wins_and_config_fills_the_rest(hub):
    r = put(hub, links=OTHER_LINKS, artist="A", trash_days=3, backups_keep=2)
    assert r.status_code == 200 and r.json()["trash_days"] == 3
    sessions: sessionmaker = hub.app.state.sessions
    with sessions() as db:
        rt = effective(db, hub.app.state.settings)
    assert ([link.text for link in rt.links], rt.artist, rt.trash_days, rt.backups_keep) == (["mine.example"], "A", 3, 2)
    # GET reflects it, and other read paths use the effective value, not the config
    assert hub.get("/api/settings").json() == {"links": OTHER_LINKS, "artist": "A", "trash_days": 3, "backups_keep": 2}
    assert hub.get("/api/trash").json()["grace_days"] == 3


def test_an_empty_value_is_an_explicit_blank_not_a_reset(hub):
    put(hub)
    # the config says artist "Tester" and two links: a blank that was a reset would bring them back
    assert hub.get("/api/settings").json() == {"links": [], "artist": "", "trash_days": 14, "backups_keep": 7}


def test_negative_values_are_refused(hub):
    assert put(hub, trash_days=-1, backups_keep=0).status_code == 422


def test_a_link_must_be_safe_to_show_and_fit_the_watermark(hub):
    for bad in (
        {"text": "x", "url": "javascript:alert(1)"},  # guests click this
        {"text": "", "url": ""},
        {"text": "x" * 41},
    ):
        assert put(hub, links=[bad]).status_code == 422, bad
    assert put(hub, links=[{"text": "x"}] * 5).status_code == 422  # the watermark stacks at most four
    assert put(hub, links=[{"text": "x"}] * 4).status_code == 200


def test_a_reset_that_would_leave_a_marked_event_without_an_artist_is_refused(hub, event):
    hub.app.state.settings.artist = ""
    put(hub, artist="A")
    assert hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": True}).status_code == 200
    assert put(hub, artist="").status_code == 422
    assert hub.delete("/api/settings").status_code == 422
    assert hub.get("/api/settings").json()["artist"] == "A"


def test_reset_hands_every_setting_back_to_the_config(hub):
    put(hub, links=OTHER_LINKS, artist="A", trash_days=3, backups_keep=2)
    r = hub.delete("/api/settings")
    assert r.status_code == 200
    assert r.json() == {"links": CONFIG_LINKS, "artist": "Tester", "trash_days": 14, "backups_keep": 7}
    assert hub.delete("/api/settings").status_code == 200  # nothing to reset is not an error
