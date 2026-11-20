"""The purge cycle: what it logs when the trash volume refuses a delete."""

import logging
from datetime import datetime

from pics.hub.photos.models import FileState, PhotoFile
from pics.hub.previews import Previews
from pics.hub.trash.ops import FileOps
from pics.hub.trash.purge import purge_cycle
from tests.helpers import db_of, first_file, register, store


def test_the_purge_cycle_logs_what_it_could_not_delete(hub, event, storage, tmp_path, hub_settings, caplog):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    jpeg = first_file(hub, event)
    with db_of(hub_settings) as db:
        f = db.get(PhotoFile, jpeg["id"])
        f.state, f.trash_path, f.trashed_at = FileState.trashed, "../not-the-trash/x.jpg", datetime(2000, 1, 1)
        db.commit()

    sessions = lambda: db_of(hub_settings)  # noqa: E731 - the cycle only calls it as a context manager
    with caplog.at_level(logging.WARNING):
        purge_cycle(
            sessions, storage, Previews(hub_settings.data_dir), hub_settings.model_copy(update={"trash_days": 1}), FileOps(sessions)
        )
    assert "refusing to delete outside the trash volume" in caplog.text


def test_a_photo_in_the_trash_takes_only_a_restore(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], decision="reject")
    store(hub, storage, tmp_path, event, pid)
    hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 2})
    card = hub.get(f"/api/events/{event['id']}").json()
    assert (card["photo_count"], card["trashed_count"], card["undecided_count"]) == (0, 1, 0)  # figures count what is on the NAS

    for edit in ({"decision": "keep_jpeg"}, {"decision": "undecided"}, {"rating": 4}, {"shared": True}):
        assert hub.patch(f"/api/photos/{pid}", json=edit).status_code == 400, edit
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "decision": "undecided"}).json() == {"changed": 0, "skipped": 1}  # a set is held to the same rule
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "decision": "keep_both"}).json() == {"changed": 1, "skipped": 0}  # and restores
    assert hub.patch(f"/api/photos/{pid}", json={"decision": "keep_both"}).status_code == 204
    assert hub.patch(f"/api/photos/{pid}", json={"decision": "reject"}).status_code == 204  # and changing your mind
    hub.patch(f"/api/photos/{pid}", json={"decision": "keep_both"})
    plan = hub.get(f"/api/events/{event['id']}/plan").json()
    assert (plan["restore_count"], plan["restoring"]) == (2, [pid])  # which photos, so the owner can take one back
    wrong = {"trash_count": 0, "restore_count": 2, "token": "not-this-plan"}  # same counts, different files
    assert hub.post(f"/api/events/{event['id']}/apply", json=wrong).status_code == 409
