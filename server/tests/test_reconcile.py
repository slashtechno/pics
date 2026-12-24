"""Stored previews follow the file a photo is seen through: cut again when that changes, safe to re-run after a crash."""

import io

from PIL import Image

from pics.hub.previews import Previews
from tests.conftest import needs_exiftool
from tests.helpers import apply_plan, register, store_red_blue_pair


def looks_blue(previews: Previews, pid: int) -> bool:
    img = Image.open(io.BytesIO(previews.path(pid, "large").read_bytes())).convert("RGB")
    return img.getpixel((img.width // 2, img.height // 2))[2] > 150


@needs_exiftool
def test_trashing_the_jpeg_cuts_the_previews_again_from_the_raw(hub, event, storage, tmp_path, hub_settings):
    previews = Previews(hub_settings.data_dir)
    pid = store_red_blue_pair(hub, storage, tmp_path, event, decision="keep_raw")
    assert previews.source(pid) == "camera_jpeg"  # what the importer said it cut them from

    apply_plan(hub, event["id"])  # the JPEG goes to the trash

    assert previews.source(pid) == "raw_embedded" and looks_blue(previews, pid)


@needs_exiftool
def test_a_sweep_after_a_crash_finishes_the_rebuild(hub, event, storage, tmp_path, hub_settings):
    """The file move is committed before the previews are cut. A crash between them leaves a stale stamp, and the
    next sweep (at startup, or after any later change) is the recovery."""
    previews = Previews(hub_settings.data_dir)
    pid = store_red_blue_pair(hub, storage, tmp_path, event, decision="keep_raw")
    sweeper = hub.app.state.sweeper
    original = sweeper.sweep
    sweeper.sweep = lambda *a, **k: None  # the crash: moves done, rebuild never ran
    apply_plan(hub, event["id"])
    sweeper.sweep = original
    assert previews.source(pid) == "camera_jpeg"

    sweeper.sweep()

    assert previews.source(pid) == "raw_embedded" and looks_blue(previews, pid)
    stamp = previews.rev(pid)
    sweeper.sweep()
    assert previews.rev(pid) == stamp  # nothing left to do, so nothing rewritten


@needs_exiftool
def test_previews_without_a_stamp_are_made_again(hub, event, storage, tmp_path, hub_settings):
    previews = Previews(hub_settings.data_dir)
    pid = store_red_blue_pair(hub, storage, tmp_path, event)
    (previews.root / str(pid) / "source").unlink()  # made before previews were stamped
    assert previews.source(pid) is None

    hub.app.state.sweeper.sweep()

    assert previews.source(pid) == "camera_jpeg" and not looks_blue(previews, pid)


def test_a_photo_with_nothing_left_to_cut_from_keeps_its_previews(hub, event, hub_settings):
    previews = Previews(hub_settings.data_dir)
    pid = register(hub, event["id"], kinds=("jpeg",))  # registered, never uploaded: no file on the NAS yet
    before = previews.rev(pid)

    hub.app.state.sweeper.sweep()

    assert (previews.source(pid), previews.rev(pid)) == ("camera_jpeg", before)
