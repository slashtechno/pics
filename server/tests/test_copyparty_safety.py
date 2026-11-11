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

