"""The interrupted-upload sweep: junk leaves `_incoming` through the trash volume; the photos volume
never gets a delete. Run against a real copyparty: that account's refusals are the safety property.
Aging is simulated by looking at a future clock, which leaves the files' own mtimes alone."""

import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from pics.hub.trash.purge import purge_incoming_junk, sweep_incoming
from pics.storage import StorageError, StoredFile, join


def junk() -> Path:
    tmp = Path(tempfile.mkdtemp()) / "junk.jpg"
    tmp.write_bytes(b"truncated")  # what an interrupted PUT leaves
    return tmp


def test_junk_sweeps_to_the_trash_after_a_day_and_purges_after_the_grace_days(storage):
    incoming = join(storage.root, "_incoming")
    trash_incoming = join(storage.trash_root, "_incoming")
    storage.upload(junk(), join(incoming, "123-1-DSC_0001.JPG"))

    assert sweep_incoming(storage) == 0  # an hour later, but only a day counts
    assert sweep_incoming(storage, now=datetime.now() + timedelta(days=2)) == 1
    assert storage.list_files(incoming) == []
    assert [f.name for f in storage.list_files(trash_incoming)] == ["123-1-DSC_0001.JPG"]

    deleted, errors = purge_incoming_junk(storage, days=14)
    assert (deleted, errors) == (0, [])  # the same hour as the sweep: still inside the grace
    deleted, errors = purge_incoming_junk(storage, now=datetime.now() + timedelta(days=30), days=14)
    assert (deleted, errors) == (1, [])
    assert storage.list_files(trash_incoming) == []


def test_a_name_collision_gets_a_suffix(storage):
    """Two uploads of the same file, one crashed mid-move: nothing the sweep does destroys the other."""
    storage.upload(junk(), join(storage.trash_root, "_incoming/555-DSC_0002.JPG"))
    storage.upload(junk(), join(storage.root, "_incoming/555-DSC_0002.JPG"))
    assert sweep_incoming(storage, now=datetime.now() + timedelta(days=2)) == 1
    assert sorted(f.name for f in storage.list_files(join(storage.trash_root, "_incoming"))) == [
        "555-DSC_0002-1.JPG",
        "555-DSC_0002.JPG",
    ]
    assert storage.list_files(join(storage.root, "_incoming")) == []


class _FailingStorage:
    root, trash_root = "/photos/t", "/photos-trash/t"

    def __init__(self, taken: bool):
        self.taken, self.moves = taken, 0

    def list_files(self, folder):
        return [StoredFile("a.jpg", 0, 0)]

    def move(self, src, dest):
        self.moves += 1
        raise StorageError("boom")

    def exists(self, path):
        return self.taken


def test_the_sweep_retries_only_when_the_destination_name_is_taken():
    broken = _FailingStorage(taken=False)
    assert sweep_incoming(broken) == 0 and broken.moves == 1  # a real failure: not 20 more tries
    crowded = _FailingStorage(taken=True)
    assert sweep_incoming(crowded) == 0 and crowded.moves == 20


# --- face embeddings -------------------------------------------------------------------------------
