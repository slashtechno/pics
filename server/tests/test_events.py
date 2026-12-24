"""Events: addresses and aliases, the folder, delete and restore, the sort setting, the notice."""

from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pics.hub.db import make_engine
from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.hub.previews import Previews
from pics.hub.trash.purge import forget_finished_galleries, purge, trashed
from tests.helpers import db_of, files_of, flag_event, register, store


def test_one_address_that_a_name_can_take_over(hub, anon, event):
    """One address per event: random when created, replaced by a name the owner picks — and the value
    it used to be stays reachable as an alias, so a link already handed out doesn't die by accident."""
    original = event["address"]
    assert event["share_url"].endswith(f"/e/{original}")

    edited = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "address": "finals"}).json()
    assert edited["address"] == "finals" and edited["share_url"].endswith("/e/finals")
    assert edited["aliases"] == original  # the old address is still an address
    for address in ("finals", original):  # both resolve to the same event
        assert anon.get(f"/api/share/{address}").json()["name"] == event["name"]

    # Removing the alias is how a link is revoked
    gone = hub.patch(f"/api/events/{event['id']}", json={"aliases": ""}).json()
    assert gone["aliases"] == "" and anon.get(f"/api/share/{original}").status_code == 404
    assert anon.get("/api/share/finals").status_code == 200


def test_adding_an_alias_leaves_the_random_address_as_it_was_handed_out(hub, anon, event, hub_settings):
    original = "_Ew2Ua25vw8uG6v3PxPFoz"  # what `new_address` can make: mixed case, and characters a typed name can't have
    flag_event(hub_settings, event["id"], address=original)
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "address": "finals"})
    edited = hub.patch(f"/api/events/{event['id']}", json={"aliases": f"{original},Finals"})  # the web sends the whole list
    assert edited.status_code == 200, edited.text
    for address in ("finals", "finals", original):
        assert anon.get(f"/api/share/{address}").status_code == 200


def test_event_folder_is_readable_and_unique(hub, event):
    assert event["folder"] == "2026-10-03 Championship  game"
    again = hub.post("/api/events", json={"name": "Championship / game", "date": "2026-10-03"}).json()
    assert again["folder"].endswith(" 2")


def test_a_comma_in_a_link_never_matches_an_alias(hub, anon, event):
    """Aliases are one comma-separated column; "a,b" must not match an event that has aliases a and b."""
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "address": "finals"})
    hub.patch(f"/api/events/{event['id']}", json={"address": "championship"})  # "finals" and the random one become aliases
    aliases = hub.get(f"/api/events/{event['id']}").json()["aliases"]
    assert "," in aliases and anon.get("/api/share/finals").status_code == 200
    assert anon.get(f"/api/share/{aliases}").status_code == 404
    assert anon.get("/api/share/,").status_code == 404


def test_a_new_random_address_keeps_the_old_one_as_an_alias(hub, anon, event):
    """Nothing already handed out dies by pressing the button: the previous address becomes an alias,
    and deleting that alias is what revokes it."""
    first = event["address"]
    second = hub.post(f"/api/events/{event['id']}/new-address").json()
    assert second["address"] != first and second["aliases"] == first
    assert anon.get(f"/api/share/{first}").status_code == 404  # still private, so nothing resolves yet

    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    assert anon.get(f"/api/share/{first}").status_code == 200
    assert anon.get(f"/api/share/{second['address']}").status_code == 200

    hub.patch(f"/api/events/{event['id']}", json={"aliases": ""})
    assert anon.get(f"/api/share/{first}").status_code == 404  # revoked, on purpose
    assert anon.get(f"/api/share/{second['address']}").status_code == 200


def test_deleting_a_gallery_needs_the_name_and_hides_it_with_grace(hub, event, storage, tmp_path, hub_settings):
    pid = register(hub, event["id"])
    store(hub, storage, tmp_path, event, pid)  # both files land on the photos volume
    preview_dir = hub_settings.data_dir / "previews" / str(pid)
    assert preview_dir.exists()

    r = hub.delete(f"/api/events/{event['id']}", params={"confirmed": "wrong name"})
    assert r.status_code == 400 and event["name"] in r.json()["detail"]

    r = hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    assert r.status_code == 200, r.text
    assert (r.json()["counts"], r.json()["errors"]) == ({"moved": 2, "left": 0}, [])
    assert storage.list_files(storage.at(event["folder"])) == []  # gone from the photos volume
    assert hub.get("/api/trash").json()["file_count"] == 2  # waiting in the trash, with its grace
    assert preview_dir.exists()  # previews live until the purge finishes the gallery off
    assert hub.get(f"/api/events/{event['id']}/photos").status_code == 404  # hidden from the owner
    assert hub.get("/api/events").json() == []  # and from the list
    assert hub.post("/api/ingest/known", json={"sha256": ["a-jpeg", "a-raw"]}).json()  # rows wait, not cascaded


def test_restoring_a_deleted_gallery_brings_its_kept_files_back(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], decision="keep_jpeg")  # the RAW would be trashed by the decision
    store(hub, storage, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})

    out = hub.post(f"/api/events/{event['id']}/restore").json()
    assert (out["counts"], out["errors"]) == ({"restored": 1}, [])
    states = {f["kind"]: f["state"] for f in files_of(hub, event["id"])}
    assert states == {"jpeg": "present", "raw": "trashed"}  # the decision decides what comes back
    assert [e["id"] for e in hub.get("/api/events").json()] == [event["id"]]  # visible again


def test_the_purge_finishes_a_deleted_gallery(hub, anon, event, storage, tmp_path, hub_settings):
    pid = register(hub, event["id"])
    store(hub, storage, tmp_path, event, pid)
    preview_dir = hub_settings.data_dir / "previews" / str(pid)
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    assert anon.get(f"/api/share/{event['address']}").status_code == 200
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    assert preview_dir.exists()  # until the purge finishes the gallery off

    db = Session(bind=make_engine(hub_settings.data_dir), expire_on_commit=False)
    event_row = db.scalar(select(Event).where(Event.id == event["id"]))
    assert event_row.deleted  # the flag is what keeps strangers out (plus visibility=private now)

    # grace ends: the purge takes the files, then forget_finished_galleries drops the rows
    purge(db, storage, Previews(hub_settings.data_dir), trashed(db))
    forget_finished_galleries(db, Previews(hub_settings.data_dir))
    assert db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event["id"])) == 0
    db.commit()

    assert hub.get("/api/trash").json()["file_count"] == 0
    assert hub.get(f"/api/events/{event['id']}/photos").status_code == 404
    assert not preview_dir.exists()  # the previews went with the rows
    assert anon.get(f"/api/share/{event['address']}").status_code == 404  # and the link stays dead


def test_deleting_while_still_uploading_is_refused(hub, event):
    register(hub, event["id"])  # never reported uploaded: pending files would be orphaned on the NAS
    r = hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    assert r.status_code == 409 and "still uploading" in r.json()["detail"]


def test_a_gallery_delete_restarts_the_grace_of_files_an_earlier_attempt_trashed(hub, event, storage, tmp_path, hub_settings):
    """A half-done delete leaves the gallery visible; the purge must not take its early files meanwhile."""
    early = register(hub, event["id"], stem="EARLY", sha="early", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, early)
    later = register(hub, event["id"], stem="LATER", sha="later", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, later)
    long_ago = datetime.now() - timedelta(days=30)
    with db_of(hub_settings) as db:
        row = db.scalar(select(PhotoFile).where(PhotoFile.photo_id == early))
        row.state, row.trash_path, row.trashed_at = FileState.trashed, "t/early", long_ago
        db.commit()
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    with db_of(hub_settings) as db:
        stamps = db.scalars(select(PhotoFile.trashed_at).where(PhotoFile.state == FileState.trashed)).all()
    assert len(stamps) == 2 and all(t > long_ago + timedelta(days=29) for t in stamps)


def test_the_grid_leads_with_your_stars_and_can_be_asked_for_capture_order(hub, event):
    """The order a gallery opens in is the event's setting (best first unless told otherwise) and the
    grid may ask for the other one for the visit; unrated photos keep capture order either way."""
    register(hub, event["id"], stem="DSC_1", sha="ord1")
    second = register(hub, event["id"], stem="DSC_2", sha="ord2")
    third = register(hub, event["id"], stem="DSC_3", sha="ord3")
    hub.patch(f"/api/photos/{third}", json={"rating": 5})
    hub.patch(f"/api/photos/{second}", json={"rating": 3})

    def stems(**params):
        listed = hub.get(f"/api/events/{event['id']}/photos", params=params).json()
        return [p["stem"] for p in listed]

    assert hub.get(f"/api/events/{event['id']}").json()["sort"] == "best"
    assert stems() == ["DSC_3", "DSC_2", "DSC_1"]
    assert stems(sort="time") == ["DSC_1", "DSC_2", "DSC_3"]

    hub.patch(f"/api/events/{event['id']}", json={"sort": "time"})
    assert stems() == ["DSC_1", "DSC_2", "DSC_3"]  # the event's own choice is the default
    assert stems(sort="best") == ["DSC_3", "DSC_2", "DSC_1"]


def test_an_unrated_photo_sorts_as_three_stars(hub, event):
    """Between the photos you rated above and below 3, in capture order with any real 3."""
    low, unrated, three, high = (register(hub, event["id"], stem=s, sha=s) for s in ("A_LOW", "B_NONE", "C_THREE", "D_HIGH"))
    for pid, stars in ((low, 1), (unrated, 0), (three, 3), (high, 4)):
        hub.patch(f"/api/photos/{pid}", json={"rating": stars})
    listed = hub.get(f"/api/events/{event['id']}/photos", params={"sort": "best"}).json()
    assert [p["stem"] for p in listed] == ["D_HIGH", "B_NONE", "C_THREE", "A_LOW"]
    assert listed[1]["rating"] == 0  # what the screen shows is untouched


def test_a_sort_the_server_does_not_know_is_refused(hub, event):
    assert hub.patch(f"/api/events/{event['id']}", json={"sort": "sharpest"}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"sort": "time"}).status_code == 200


def test_the_notice_is_rendered_for_guests_and_nothing_tag_shaped_survives(hub, anon, event):
    """The owner types markdown and gets it back untouched; guests get the subset — and no tag anyone
    typed, whatever it was. This is the one piece of owner text a guest's page draws as markup."""
    typed = "**Free to use** with credit\n<script>alert(1)</script> at instagram.com/you\n[me](javascript:alert(1))"
    out = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "notice": typed}).json()
    assert out["notice"] == typed  # the editor gets back exactly what was typed

    rendered = anon.get(f"/api/share/{out['address']}").json()["notice"]
    assert "<strong>Free to use</strong>" in rendered
    assert "<br" in rendered  # a newline stays a line
    assert '<a href="http://instagram.com/you"' in rendered  # a bare address is a link
    assert "<script" not in rendered  # not a tag
    assert "&lt;script&gt;" in rendered  # escaped: it reads as the text it is
    assert 'href="javascript:' not in rendered  # a link that tried to be script isn't a link

    hub.patch(f"/api/events/{event['id']}", json={"notice": ""})
    assert anon.get(f"/api/share/{out['address']}").json()["notice"] == ""


def test_a_notice_longer_than_the_limit_is_refused(hub, event):
    assert hub.patch(f"/api/events/{event['id']}", json={"notice": "x" * 601}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"notice": "x" * 600}).status_code == 200


def test_restore_stays_deleted_until_every_kept_file_is_back(hub, event, storage, tmp_path, copyparty_server):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    for f in (copyparty_server["disk"].parent / "photos-trash").rglob("*-DSC_1.jpeg"):
        f.unlink()  # the trashed copy is gone, so the move back fails

    out = hub.post(f"/api/events/{event['id']}/restore").json()
    assert out["errors"]
    assert hub.get("/api/events").json() == []  # still hidden: nothing came back
    assert [e["id"] for e in hub.get("/api/events", params={"include_deleted": True}).json()] == [event["id"]]


def test_an_event_name_cannot_be_blank(hub, event, hub_settings):
    for name in ("", "   "):
        assert hub.post("/api/events", json={"name": name, "date": "2026-10-03"}).status_code == 422
        assert hub.patch(f"/api/events/{event['id']}", json={"name": name}).status_code == 422
    # an event that already has an empty name can't be deleted by leaving the confirmation empty
    with db_of(hub_settings) as db:
        db.execute(update(Event).where(Event.id == event["id"]).values(name=""))
        db.commit()
    assert hub.delete(f"/api/events/{event['id']}").status_code == 400


def test_a_visibility_the_server_does_not_know_is_refused(hub, event):
    assert hub.patch(f"/api/events/{event['id']}", json={"visibility": "public"}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"}).status_code == 200
