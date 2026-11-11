"""A move that fails partway must not leave a stuck photo behind. Between two filesystems copyparty copies, and a
full disk leaves a truncated file at the destination. These use a faked server, because making a real copyparty
run out of disk needs two filesystems; what a real one does is recorded in docs/dumps/2026-11-10-storage-plan.md."""

import httpx
import pytest

from pics.config import CopypartySettings
from pics.storage import StorageError, join
from pics.storage.copyparty import Copyparty

PHOTOS, TRASH = "/photos", "/photos-trash"


def move_that_fails(files: dict[str, int], status: int = 500):
    """A Copyparty whose server fails every move with `status`, lists `files` ({path: size}) and records deletes."""
    deleted: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if "move" in request.url.params:
            return httpx.Response(status)
        if "delete" in request.url.params:
            deleted.append(request.url.path)
            return httpx.Response(200)
        folder = request.url.path.rstrip("/")
        listing = [{"href": p.rsplit("/", 1)[1], "sz": size} for p, size in files.items() if p.rsplit("/", 1)[0] == folder]
        return httpx.Response(200, json={"files": listing, "dirs": []})

    storage = Copyparty(CopypartySettings(url="http://copyparty.invalid", password="x", root=PHOTOS, trash_root=TRASH))
    storage._http = httpx.Client(base_url="http://copyparty.invalid", transport=httpx.MockTransport(handler))
    return storage, deleted


SRC, DEST = join(PHOTOS, "ev/a.NEF"), join(TRASH, "1-ev/a.NEF")


def test_a_truncated_copy_in_the_trash_is_removed_so_a_retry_can_work():
    storage, deleted = move_that_fails({SRC: 100, DEST: 60})
    with pytest.raises(StorageError):
        storage.move(SRC, DEST)
    assert deleted == [DEST]


def test_a_truncated_copy_the_account_cannot_delete_is_named_in_the_error():
    src, dest = join(TRASH, "1-ev/a.NEF"), join(PHOTOS, "ev/a.NEF")
    storage, deleted = move_that_fails({src: 100, dest: 60})
    with pytest.raises(StorageError, match=dest):
        storage.move(src, dest)
    assert deleted == []


@pytest.mark.parametrize("dest_size", [100, 140], ids=["same size", "larger"])
def test_a_destination_that_is_not_smaller_than_the_source_is_never_deleted(dest_size):
    storage, deleted = move_that_fails({SRC: 100, DEST: dest_size})
    with pytest.raises(StorageError):
        storage.move(SRC, DEST)
    assert deleted == []


def test_a_refused_move_never_deletes_the_file_already_at_the_destination():
    storage, deleted = move_that_fails({SRC: 100, DEST: 60}, status=400)
    with pytest.raises(StorageError):
        storage.move(SRC, DEST)
    assert deleted == []


def test_a_failed_move_with_nothing_at_the_destination_deletes_nothing():
    storage, deleted = move_that_fails({SRC: 100})
    with pytest.raises(StorageError):
        storage.move(SRC, DEST)
    assert deleted == []
