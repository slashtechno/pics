"""A photo whose last file is purged from the trash goes entirely, leaving only its hashes; importing can bring it back."""

from datetime import date

from sqlalchemy import func, select

from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, Photo, PhotoFile, PhotoNumber, PurgedFile
from pics.hub.previews import Previews
from pics.hub.stats.models import Stat
from pics.hub.trash.purge import retire_purged_photos
from tests.helpers import apply_plan, db_of, empty_trash, files_of, ingest, register, store


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def _apply_and_empty_trash(hub, event_id, files) -> None:
    assert apply_plan(hub, event_id).json()["counts"]["trashed"] == files
    assert empty_trash(hub).json()["counts"] == {"deleted": files}


def _known(hub, *hashes) -> dict[str, dict]:
    return {k["sha256"]: k for k in hub.post("/api/ingest/known", json={"sha256": list(hashes)}).json()}


def test_purging_the_last_file_removes_the_photo_and_everything_derived_from_it(
    hub, event, storage, tmp_path, hub_settings
):
    pid = register(hub, event["id"], decision="reject", numbers=["7"])
    store(hub, storage, tmp_path, event, pid)
    with db_of(hub_settings) as db:
        db.add(Stat(event_id=event["id"], photo_id=pid, day=date.today(), kind="view", label="", count=3))
        db.get(Event, event["id"]).cover_photo_id = pid
        db.commit()
    assert (hub_settings.data_dir / "previews" / str(pid)).exists()

    _apply_and_empty_trash(hub, event["id"], 2)

    with db_of(hub_settings) as db:
        assert (_count(db, Photo), _count(db, PhotoFile), _count(db, PhotoNumber)) == (0, 0, 0)
        assert _count(db, Stat) == 0
        assert db.get(Event, event["id"]).cover_photo_id is None
        assert set(db.scalars(select(PurgedFile.sha256))) == {"a-jpeg", "a-raw"}
    assert not (hub_settings.data_dir / "previews" / str(pid)).exists()


def test_a_crash_between_the_last_file_and_the_cleanup_is_finished_by_the_next_pass(
    hub, event, storage, tmp_path, hub_settings
):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    register(hub, event["id"], stem="DSC_2", sha="b", kinds=("jpeg",))
    with db_of(hub_settings) as db:  # what is left if the process died after the per-file commit
        f = db.scalar(select(PhotoFile).where(PhotoFile.sha256 == "a-jpeg"))
        f.state, f.path = FileState.deleted, None
        db.delete(db.scalar(select(PhotoFile).where(PhotoFile.sha256 == "b-jpeg")))  # or after a forget dropped the last row
        db.commit()

        assert retire_purged_photos(db, Previews(hub_settings.data_dir)) == 2
        assert retire_purged_photos(db, Previews(hub_settings.data_dir)) == 0  # and running it again changes nothing
        assert (_count(db, Photo), _count(db, PurgedFile)) == (0, 1)  # the photo that had no rows has no hash to keep


def test_a_purged_file_is_a_duplicate_until_the_import_says_otherwise(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], decision="reject")
    store(hub, storage, tmp_path, event, pid)
    _apply_and_empty_trash(hub, event["id"], 2)

    known = _known(hub, "a-jpeg")["a-jpeg"]
    assert known["purged"] and known["file_id"] is None and known["photo_id"] is None
    assert ingest(hub, event["id"]).status_code == 409

    again = ingest(hub, event["id"], reimport=True)
    assert again.status_code == 200, again.text
    assert not _known(hub, "a-jpeg", "a-raw")["a-jpeg"]["purged"]
    assert ingest(hub, event["id"], reimport=True).status_code == 409  # now it is live, and live files never re-import


def test_reimporting_a_purged_file_of_a_live_photo_gives_the_row_back_and_undoes_keep_only_the_other(
    hub, event, storage, tmp_path, hub_settings
):
    pid = register(hub, event["id"], decision="keep_jpeg")
    store(hub, storage, tmp_path, event, pid)
    _apply_and_empty_trash(hub, event["id"], 1)
    raw = {"kind": "raw", "name": "DSC_1.raw", "size": 1, "sha256": "a-raw"}

    assert hub.post(f"/api/ingest/photos/{pid}/files", json=[raw]).status_code == 409  # not without the option
    r = hub.post(f"/api/ingest/photos/{pid}/files", params={"reimport": True}, json=[raw])
    assert r.status_code == 200, r.text
    assert r.json()[0]["decision_reset"] is True

    with db_of(hub_settings) as db:
        assert _count(db, PhotoFile) == 2  # the purged row was reused, not duplicated
        assert db.get(Photo, pid).decision.value == "undecided"
    assert {f["kind"]: f["state"] for f in files_of(hub, event["id"], pid)} == {"jpeg": "present", "raw": "pending"}


def test_reimporting_a_file_of_a_rejected_photo_undoes_the_reject(hub, event, storage, tmp_path):
    """Rejected after its RAW was purged: left alone, the next apply would trash the file just asked back."""
    pid = register(hub, event["id"], decision="keep_jpeg")
    store(hub, storage, tmp_path, event, pid)
    _apply_and_empty_trash(hub, event["id"], 1)
    hub.patch(f"/api/photos/{pid}", json={"decision": "reject"})
    raw = {"kind": "raw", "name": "DSC_1.raw", "size": 1, "sha256": "a-raw"}
    r = hub.post(f"/api/ingest/photos/{pid}/files", params={"reimport": True}, json=[raw])
    assert r.json()[0]["decision_reset"] is True
    assert hub.get(f"/api/events/{event['id']}/plan").json()["trash_count"] == 0


def test_forgetting_unfinished_uploads_keeps_the_hash_of_a_file_that_was_already_purged(hub, event, hub_settings):
    pid = register(hub, event["id"])  # a jpeg and a raw, neither uploaded
    jpeg = next(f for f in files_of(hub, event["id"], pid) if f["kind"] == "jpeg")
    with db_of(hub_settings) as db:
        db.get(PhotoFile, jpeg["id"]).state = FileState.deleted
        db.commit()

    assert hub.delete(f"/api/events/{event['id']}/pending", params={"arrived": 0, "forgotten": 1}).status_code == 200

    assert _known(hub, "a-jpeg")["a-jpeg"]["purged"]  # the raw never existed for the hub; the purged jpeg is remembered
    assert "a-raw" not in _known(hub, "a-raw")
