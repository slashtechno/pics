"""Preview files: a revision that always changes with the images, and is never cached for good mid-save."""

import os
import time

from pics.hub.previews import Previews


def test_a_save_always_gives_a_new_revision_even_when_the_clock_has_not_moved(tmp_path):
    previews = Previews(tmp_path)
    previews.save(1, b"a", b"a", "camera_jpeg")
    stamp = previews.root / "1" / "source"
    far = stamp.stat().st_mtime_ns + 10**12
    os.utime(stamp, ns=(far, far))  # as if the filesystem's clock were coarse or behind
    first = previews.rev(1)
    previews.save(1, b"b", b"b", "camera_jpeg")
    assert previews.rev(1) != first


def test_a_request_in_the_middle_of_a_save_sees_no_revision(tmp_path, monkeypatch):
    previews = Previews(tmp_path)
    previews.save(1, b"old", b"old", "camera_jpeg")
    seen = []
    monkeypatch.setattr(Previews, "_write", staticmethod(lambda path, data: seen.append(previews.rev(1))))
    previews.save(1, b"new", b"new", "camera_jpeg")
    assert seen == ["0", "0"]  # old bytes' revision must not be paired with new bytes


def test_a_missing_preview_file_is_a_404_not_a_crash(hub, event):
    from tests.helpers import register

    pid = register(hub, event["id"])
    hub.app.state.previews.path(pid, "thumb").unlink()
    assert hub.get(f"/api/photos/{pid}/preview/thumb").status_code == 404


def test_the_sweep_removes_only_old_folders_of_photos_that_are_gone(tmp_path):
    previews = Previews(tmp_path)
    for pid in (1, 2, 3):
        previews.save(pid, b"t", b"l", "camera_jpeg")
    old = time.time() - 7200
    for pid in (1, 2):  # 3 was just written, like a photo registered a moment ago
        os.utime(previews.root / str(pid), (old, old))

    assert previews.sweep_orphans({1}) == 1
    assert sorted(p.name for p in previews.root.iterdir()) == ["1", "3"]
