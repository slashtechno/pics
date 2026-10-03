"""The photos account must be unable to destroy anything. If one of these fails, stop and fix
the copyparty config before running the app against real photos."""

import httpx
import pytest

from proofs.copyparty import CopypartyError, join


@pytest.fixture
def photo(copyparty, tmp_path):
    local = tmp_path / "DSC_0001.JPG"
    local.write_bytes(b"original")
    dest = join(copyparty.root, "ev", "DSC_0001.JPG")
    assert copyparty.upload(local, dest).path == dest
    return dest


def test_cannot_delete(copyparty, photo, cp_settings):
    r = httpx.post(cp_settings.url + photo, params={"delete": ""}, headers={"PW": cp_settings.password})
    assert r.status_code == 403
    r = httpx.request("DELETE", cp_settings.url + photo, headers={"PW": cp_settings.password})
    assert r.status_code == 403
    assert copyparty.read(photo) == b"original"


def test_upload_never_overwrites(copyparty, photo, tmp_path):
    other = tmp_path / "other"
    other.write_bytes(b"replacement")
    up = copyparty.upload(other, photo)
    assert up.path != photo
    assert copyparty.read(photo) == b"original"


def test_replace_flag_does_not_overwrite(copyparty, photo, cp_settings):
    folder = photo.rsplit("/", 1)[0]
    httpx.post(
        cp_settings.url + folder + "/",
        params={"j": "", "replace": ""},
        headers={"PW": cp_settings.password},
        files={"f": ("DSC_0001.JPG", b"replacement")},
    )
    assert copyparty.read(photo) == b"original"


def test_move_refuses_existing_target_and_raises(copyparty, photo, tmp_path):
    other = tmp_path / "x"
    other.write_bytes(b"x")
    up = copyparty.upload(other, join(copyparty.root, "ev", "x"))
    with pytest.raises(CopypartyError):
        copyparty.move(up.path, photo)
    assert copyparty.read(photo) == b"original"


def test_move_to_trash_volume_creates_folders_and_round_trips(copyparty, photo):
    trash = join(copyparty.trash_root, "ev", "1-DSC_0001.JPG")
    copyparty.move(photo, trash)
    assert copyparty.read(trash) == b"original"
    copyparty.move(trash, photo)
    assert copyparty.read(photo) == b"original"


def test_delete_only_works_in_the_trash_volume(copyparty, photo):
    with pytest.raises(CopypartyError, match="refusing"):
        copyparty.delete(photo)  # refused by our code before it reaches copyparty
    trash = join(copyparty.trash_root, "ev", "1-DSC_0001.JPG")
    copyparty.move(photo, trash)
    copyparty.delete(trash)
    assert copyparty.list_files(join(copyparty.trash_root, "ev")) == []
    copyparty.delete(trash)  # already gone (say, deleted by hand): not an error


def test_cannot_write_outside_its_volume(copyparty, photo):
    with pytest.raises(CopypartyError):
        copyparty.move(photo, "/escaped.JPG")
