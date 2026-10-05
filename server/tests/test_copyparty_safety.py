"""The photos account must be unable to destroy anything. If one of these fails, stop and fix
the copyparty config before running the app against real photos."""

import httpx
import pytest

from pics.copyparty import CopypartyError, join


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


def test_upload_never_overwrites(storage, photo, tmp_path):
    other = tmp_path / "other"
    other.write_bytes(b"replacement")
    up = storage.upload(other, photo)
    assert up.path != photo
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


def test_move_refuses_existing_target_and_raises(storage, photo, tmp_path):
    other = tmp_path / "x"
    other.write_bytes(b"x")
    up = storage.upload(other, join(storage.root, "ev", "x"))
    with pytest.raises(CopypartyError):
        storage.move(up.path, photo)
    assert storage.read(photo) == b"original"


def test_move_to_trash_volume_creates_folders_and_round_trips(storage, photo):
    trash = join(storage.trash_root, "ev", "1-DSC_0001.JPG")
    storage.move(photo, trash)
    assert storage.read(trash) == b"original"
    storage.move(trash, photo)
    assert storage.read(photo) == b"original"


def test_delete_only_works_in_the_trash_volume(storage, photo):
    with pytest.raises(CopypartyError, match="refusing"):
        storage.delete(photo)  # refused by our code before it reaches copyparty
    trash = join(storage.trash_root, "ev", "1-DSC_0001.JPG")
    storage.move(photo, trash)
    storage.delete(trash)
    assert storage.list_files(join(storage.trash_root, "ev")) == []
    storage.delete(trash)  # already gone (say, deleted by hand): not an error


def test_cannot_write_outside_its_volume(storage, photo):
    with pytest.raises(CopypartyError):
        storage.move(photo, "/escaped.JPG")
