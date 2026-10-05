"""What every storage backend must guarantee. These run against each backend in BACKENDS, against the real
service, never a mock: the refusals below are the safety properties (docs/storage.md).

To add a backend: write a factory that returns a `Storage` with its own `root` and `trash_root` for the
test, add it to BACKENDS, and make every test here pass.
"""

import pytest

from pics.storage import Storage, StorageError, join, open_storage

BACKENDS = {"copyparty": lambda cp_settings: open_storage(cp_settings)}


@pytest.fixture(params=sorted(BACKENDS))
def backend(request, cp_settings) -> Storage:
    return BACKENDS[request.param](cp_settings)


def put(backend: Storage, tmp_path, data: bytes = b"original", name: str = "a.jpg", folder: str = "ev") -> str:
    local = tmp_path / name
    local.write_bytes(data)
    dest = join(backend.root, folder, name)
    assert backend.upload(local, dest).path == dest
    return dest


def test_upload_creates_folders_and_reports_a_checksum_that_matches_the_local_bytes(backend, tmp_path):
    local = tmp_path / "a.jpg"
    local.write_bytes(b"original")
    up = backend.upload(local, join(backend.root, "deep", "er", "a.jpg"))
    mine = backend.new_checksum()
    mine.update(b"original")
    assert up.checksum == mine.hexdigest()
    assert backend.stored_checksum(up.path) == up.checksum


def test_upload_never_overwrites(backend, tmp_path):
    dest = put(backend, tmp_path)
    other = tmp_path / "other"
    other.write_bytes(b"replacement")
    up = backend.upload(other, dest)
    assert up.path != dest
    assert backend.read(dest) == b"original"
    assert backend.read(up.path) == b"replacement"


def test_a_missing_folder_is_empty_not_an_error(backend):
    assert backend.list_files(join(backend.root, "nothing-here")) == []
    assert not backend.exists(join(backend.root, "nothing-here", "a.jpg"))
    assert list(backend.walk(join(backend.root, "nothing-here"))) == []


def test_list_walk_and_exists_see_what_was_stored(backend, tmp_path):
    top = put(backend, tmp_path, name="a.jpg", folder="ev")
    deep = put(backend, tmp_path, data=b"deeper", name="b.jpg", folder="ev/sub")
    assert [(f.name, f.size) for f in backend.list_files(join(backend.root, "ev"))] == [("a.jpg", 8)]
    assert sorted(backend.walk(join(backend.root, "ev"))) == sorted([(top, 8), (deep, 6)])
    assert backend.exists(top) and not backend.exists(join(backend.root, "ev", "nope.jpg"))
    assert backend.can_list(backend.root)


def test_stream_and_read_return_the_bytes(backend, tmp_path):
    path = put(backend, tmp_path, data=b"x" * 3_000_000)
    with backend.stream(path) as chunks:
        assert b"".join(chunks) == b"x" * 3_000_000
    assert backend.read(path) == b"x" * 3_000_000


def test_move_creates_folders_and_round_trips_through_the_trash(backend, tmp_path):
    path = put(backend, tmp_path)
    trash = join(backend.trash_root, "ev", "1-a.jpg")
    backend.move(path, trash)
    assert backend.read(trash) == b"original" and not backend.exists(path)
    backend.move(trash, path)
    assert backend.read(path) == b"original"


def test_move_onto_an_existing_file_fails_and_changes_nothing(backend, tmp_path):
    first = put(backend, tmp_path, name="a.jpg")
    second = put(backend, tmp_path, data=b"second", name="b.jpg")
    with pytest.raises(StorageError):
        backend.move(second, first)
    assert backend.read(first) == b"original" and backend.read(second) == b"second"


def test_delete_works_in_the_trash_and_a_second_delete_is_not_an_error(backend, tmp_path):
    path = put(backend, tmp_path)
    trash = join(backend.trash_root, "ev", "1-a.jpg")
    backend.move(path, trash)
    backend.delete(trash)
    assert backend.list_files(join(backend.trash_root, "ev")) == []
    backend.delete(trash)


@pytest.mark.parametrize(
    "outside",
    [
        lambda b, p: p,  # the file itself
        lambda b, p: join(b.trash_root + "-lookalike", "a.jpg"),  # a longer name with the trash root as its prefix
        lambda b, p: join(b.trash_root, "..", p.lstrip("/")),  # climbing out of the trash root
    ],
    ids=["photos volume", "lookalike prefix", "dot-dot"],
)
def test_delete_is_refused_outside_the_trash_and_the_file_survives(backend, tmp_path, outside):
    path = put(backend, tmp_path)
    with pytest.raises(StorageError, match="refusing"):
        backend.delete(outside(backend, path))
    assert backend.read(path) == b"original"


def test_a_file_inside_the_mount_is_already_stored_one_outside_is_not(backend, tmp_path):
    mount = tmp_path / "mount"
    (mount / "ev").mkdir(parents=True)
    inside, outside = mount / "ev" / "a.jpg", tmp_path / "b.jpg"
    inside.write_bytes(b"x")
    outside.write_bytes(b"x")
    assert backend.stored_path(inside) is None  # no mount configured
    backend.mount = mount
    assert backend.stored_path(inside) == join(backend.root, "ev", "a.jpg")
    assert backend.stored_path(outside) is None
