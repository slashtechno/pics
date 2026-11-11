"""The copyparty account must be unable to destroy anything. If one of these fails, stop and fix the
copyparty config before running the app against real photos. Guarantees every backend shares are in
test_storage_contract.py; these are copyparty's own permission checks."""

import httpx
import pytest

from pics.storage import StorageError, join
from pics.storage.copyparty import Copyparty


@pytest.fixture
def photo(storage, tmp_path):
    local = tmp_path / "DSC_0001.JPG"
    local.write_bytes(b"original")
    dest = join(storage.root, "ev", "DSC_0001.JPG")
    assert storage.upload(local, dest).path == dest
    return dest


def test_cannot_delete(storage, photo, cp_settings):
    r = httpx.post(cp_settings.url + photo, params={"delete": ""}, headers={"PW": cp_settings.password})
    assert r.status_code == 403
    r = httpx.request("DELETE", cp_settings.url + photo, headers={"PW": cp_settings.password})
    assert r.status_code == 403
    assert storage.read(photo) == b"original"


def test_replace_flag_does_not_overwrite(storage, photo, cp_settings):
    folder = photo.rsplit("/", 1)[0]
    httpx.post(
        cp_settings.url + folder + "/",
        params={"j": "", "replace": ""},
        headers={"PW": cp_settings.password},
        files={"f": ("DSC_0001.JPG", b"replacement")},
    )
    assert storage.read(photo) == b"original"


def test_cannot_write_outside_its_volume(storage, photo):
    with pytest.raises(StorageError):
        storage.move(photo, "/escaped.JPG")


def test_a_dead_link_is_a_storage_error_not_an_http_library_error(cp_settings):
    storage = Copyparty(cp_settings)
    storage._http.close()
    storage._http = httpx.Client(base_url="http://127.0.0.1:1", timeout=1)
    with pytest.raises(StorageError):
        storage.list_files(cp_settings.root)


def _move_that_fails(cp_settings, files, status=500):
    """A Copyparty whose server answers every move with `status`, lists `files` ({path: size}) and records deletes."""
    deleted = []

    def handler(request: httpx.Request) -> httpx.Response:
        if "move" in request.url.params:
            return httpx.Response(status)
        if "delete" in request.url.params:
            deleted.append(request.url.path)
            return httpx.Response(200)
        folder = request.url.path.rstrip("/")
        listing = [{"href": p.rsplit("/", 1)[1], "sz": size} for p, size in files.items() if p.rsplit("/", 1)[0] == folder]
        return httpx.Response(200, json={"files": listing, "dirs": []})

    storage = Copyparty(cp_settings)
    storage._http = httpx.Client(base_url="http://copyparty.test", transport=httpx.MockTransport(handler))
    return storage, deleted


def test_a_move_cut_short_by_a_full_disk_removes_its_partial_copy_in_the_trash(cp_settings):
    src, dest = join(cp_settings.root, "ev/a.NEF"), join(cp_settings.trash_root, "1-ev/a.NEF")
    storage, deleted = _move_that_fails(cp_settings, {src: 100, dest: 60})
    with pytest.raises(StorageError, match="safe to try again"):
        storage.move(src, dest)
    assert deleted == [dest]


def test_a_partial_copy_the_account_cannot_delete_is_named_in_the_error(cp_settings):
    src, dest = join(cp_settings.trash_root, "1-ev/a.NEF"), join(cp_settings.root, "ev/a.NEF")
    storage, deleted = _move_that_fails(cp_settings, {src: 100, dest: 60})
    with pytest.raises(StorageError, match=r"partial file at .*ev/a\.NEF"):
        storage.move(src, dest)
    assert deleted == []


def test_a_refused_move_never_deletes_the_file_already_at_the_destination(cp_settings):
    src, dest = join(cp_settings.root, "ev/a.NEF"), join(cp_settings.trash_root, "1-ev/a.NEF")
    storage, deleted = _move_that_fails(cp_settings, {src: 100, dest: 60}, status=400)
    with pytest.raises(StorageError):
        storage.move(src, dest)
    assert deleted == []


def test_a_failed_move_with_nothing_at_the_destination_deletes_nothing(cp_settings):
    src, dest = join(cp_settings.root, "ev/a.NEF"), join(cp_settings.trash_root, "1-ev/a.NEF")
    storage, deleted = _move_that_fails(cp_settings, {src: 100})
    with pytest.raises(StorageError):
        storage.move(src, dest)
    assert deleted == []
