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
