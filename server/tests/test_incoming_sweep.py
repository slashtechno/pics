"""The interrupted-upload sweep: junk leaves `_incoming` through the trash volume; the photos volume
never gets a delete. Run against a real copyparty: that account's refusals are the safety property.
Aging is simulated by looking at a future clock, which leaves the files' own mtimes alone."""

import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from pics.copyparty import join
from pics.hub.trash.purge import purge_incoming_junk, sweep_incoming


def junk() -> Path:
    tmp = Path(tempfile.mkdtemp()) / "junk.jpg"
    tmp.write_bytes(b"truncated")  # what an interrupted PUT leaves
    return tmp


def test_junk_sweeps_to_the_trash_after_a_day_and_purges_after_the_grace_days(copyparty):
    incoming = join(copyparty.root, "_incoming")
    trash_incoming = join(copyparty.trash_root, "_incoming")
    copyparty.upload(junk(), join(incoming, "123-1-DSC_0001.JPG"))

    assert sweep_incoming(copyparty) == 0  # an hour later, but only a day counts
    assert sweep_incoming(copyparty, now=datetime.now() + timedelta(days=2)) == 1
    assert copyparty.list_files(incoming) == []
    assert [f["name"] for f in copyparty.list_files(trash_incoming)] == ["123-1-DSC_0001.JPG"]

    deleted, errors = purge_incoming_junk(copyparty, days=14)
    assert (deleted, errors) == (0, [])  # the same hour as the sweep: still inside the grace
    deleted, errors = purge_incoming_junk(copyparty, now=datetime.now() + timedelta(days=30), days=14)
    assert (deleted, errors) == (1, [])
    assert copyparty.list_files(trash_incoming) == []


def test_a_name_collision_gets_a_suffix(copyparty):
    """Two uploads of the same file, one crashed mid-move: nothing the sweep does destroys the other."""
    copyparty.upload(junk(), join(copyparty.trash_root, "_incoming/555-DSC_0002.JPG"))
    copyparty.upload(junk(), join(copyparty.root, "_incoming/555-DSC_0002.JPG"))
    assert sweep_incoming(copyparty, now=datetime.now() + timedelta(days=2)) == 1
    assert sorted(f["name"] for f in copyparty.list_files(join(copyparty.trash_root, "_incoming"))) == [
        "555-DSC_0002-1.JPG",
        "555-DSC_0002.JPG",
    ]
    assert copyparty.list_files(join(copyparty.root, "_incoming")) == []