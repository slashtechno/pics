from datetime import datetime, timedelta

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from pics.analysis.bursts import Frame, group
from pics.analysis.files import find_pairs
from pics.analysis.metadata import read_metadata
from pics.analysis.numbers import read_numbers
from pics.analysis.preview import _owner_file, load_working_image
from pics.analysis.quality import measure
from tests.conftest import make_photo, needs_exiftool, textured_jpeg

T0 = datetime(2026, 10, 3, 12, 0, 0)


def frame(id, seconds, serial="A", dhash=0, sharpness=1.0):
    return Frame(id, serial, T0 + timedelta(seconds=seconds), dhash, sharpness)


def test_burst_groups_close_frames_and_picks_sharpest():
    bursts = group([frame(1, 0), frame(2, 0.2, sharpness=9), frame(3, 0.4), frame(4, 10)])
    assert [(b.ids, b.best_id) for b in bursts] == [([1, 2, 3], 2)]


def test_burst_splits_on_camera_scene_change_and_missing_time():
    # Each frame differs from frame 1 in one way only, so one broken rule can't hide behind another
    for other in (frame(2, 0.2, serial="B"), frame(2, 0.2, dhash=(1 << 40) - 1), Frame(2, "A", None, 0, 1.0)):
        assert group([frame(1, 0), other]) == [], other


def test_exposure_flags():
    assert measure(Image.new("RGB", (200, 200), (5, 5, 5))).exposure == "under"
    assert measure(Image.new("RGB", (200, 200), (250, 250, 250))).exposure == "over"
    assert measure(Image.new("RGB", (200, 200), (120, 110, 100))).exposure == "ok"


def test_a_night_flash_shot_is_judged_by_the_people_not_the_black_background():
    # A black night frame with a well-lit face in a quarter of it: not underexposed.
    dark = Image.new("RGB", (200, 200), (5, 5, 5))
    lit = Image.fromarray(np.full((80, 80, 3), 140, dtype=np.uint8))
    night_flash = dark.copy()
    night_flash.paste(lit, (40, 40))
    face = (0.2, 0.2, 0.4, 0.4)  # fractions, as the face detector reports them
    assert measure(night_flash, [face]).exposure == "ok"
    assert measure(night_flash).exposure == "under"  # without faces the frame rule still applies

    # A face that is itself dark means a genuinely underexposed people shot
    night_flash.paste(Image.fromarray(np.full((80, 80, 3), 30, dtype=np.uint8)), (40, 40))
    assert measure(night_flash, [face]).exposure == "under"


def test_sharpness_prefers_detail():
    sharp = Image.new("RGB", (400, 400), "white")
    d = ImageDraw.Draw(sharp)
    for x in range(0, 400, 8):
        d.line((x, 0, x, 400), fill="black", width=2)
    blurred = sharp.filter(ImageFilter.GaussianBlur(4))
    assert measure(sharp).sharpness > measure(blurred).sharpness * 5


def test_pairs_raw_with_jpeg_case_insensitively(tmp_path):
    for name in ["DSC_1.JPG", "DSC_1.NEF", "DSC_2.nef", "IMG_3.jpeg", "notes.txt", ".DSC_9.JPG"]:
        (tmp_path / name).write_bytes(b"x")
    pairs = {p.stem: (p.jpeg and p.jpeg.name, p.raw and p.raw.name) for p in find_pairs(tmp_path)}
    assert pairs == {"DSC_1": ("DSC_1.JPG", "DSC_1.NEF"), "DSC_2": (None, "DSC_2.nef"), "IMG_3": ("IMG_3.jpeg", None)}


def test_two_files_of_one_kind_with_the_same_name_are_both_kept(tmp_path):
    # e.g. a DNG converted from the NEF beside it: dropping either silently would lose a photo when the card is wiped
    for name in ["A.JPG", "A.NEF", "A.DNG", "B.JPG", "B.jpeg"]:
        (tmp_path / name).write_bytes(b"x")
    pairs = [{p.name for _, p in pair.files} for pair in find_pairs(tmp_path)]
    assert sorted(pairs, key=sorted) == [{"A.DNG"}, {"A.JPG", "A.NEF"}, {"B.JPG"}, {"B.jpeg"}]


@needs_exiftool
def test_metadata_reads_rating_and_subsecond_time(tmp_path):
    p = make_photo(tmp_path / "a.jpg", when=T0, subsec="038", rating=4, serial="77")
    m = read_metadata([p])[p]
    assert (m.rating, m.serial, m.camera) == (4, "77", "TEST CAM")
    assert m.captured_at == T0.replace(microsecond=38000)  # .038 s, not .38 s


def test_reads_jersey_numbers_not_other_text():
    img = Image.new("RGB", (1600, 1067), (30, 80, 30))
    from PIL import ImageFont

    d = ImageDraw.Draw(img)
    d.rectangle((600, 250, 1000, 900), fill=(200, 30, 30))
    d.text((640, 380), "23", font=ImageFont.load_default(size=240), fill="white")
    d.text((80, 80), "GO TIGERS 2026", font=ImageFont.load_default(size=60), fill="yellow")
    assert read_numbers(img) == ["23"]


def _jpeg_claiming(width: int, height: int) -> bytes:
    """A small valid JPEG whose header claims huge dimensions: PIL reads the size at open, before any
    decode, which is what its bomb guard reacts to."""
    data = bytearray(textured_jpeg(width=64, height=48))
    sof = data.index(b"\xff\xc0")
    data[sof + 5 : sof + 7] = height.to_bytes(2, "big")
    data[sof + 7 : sof + 9] = width.to_bytes(2, "big")
    return bytes(data)


def test_a_photo_past_pils_bomb_guard_still_analyzes():
    """A stitched panorama runs to a few hundred Mpx. PIL refuses those by default (its guard is for untrusted
    uploads), so pics raises the ceiling for the owner's own files."""
    import io

    claimed = _jpeg_claiming(14700, 20000)  # 294 Mpx
    with pytest.raises(Image.DecompressionBombError):  # what PIL does with it by default
        Image.open(io.BytesIO(claimed))
    with _owner_file():  # and what pics does
        assert Image.open(io.BytesIO(claimed)).size == (14700, 20000)


def test_the_analysis_ceiling_covers_the_whole_decode_and_is_restored(tmp_path, monkeypatch):
    """The raised ceiling has to be in effect for the decode, not just the open (PIL checks both), and
    put back afterwards so nothing else in the process inherits it."""
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10_000)  # absurdly low, so an ordinary photo trips it
    path = tmp_path / "DSC_0001.JPG"
    path.write_bytes(textured_jpeg(width=800, height=600))
    with pytest.raises(Image.DecompressionBombError):
        Image.open(path)
    assert load_working_image(path, None, None, edge=400).size == (400, 300)
    assert Image.MAX_IMAGE_PIXELS == 10_000


def test_a_face_box_that_overshoots_the_frame_is_clipped_not_a_bomb():
    """The face detector returns boxes past the frame edges. The torso crop is computed from them, and an unclipped
    one can be larger than PIL's bomb guard allows, which fails an ordinary photo."""
    from pics.analysis.faces import Face
    from pics.analysis.numbers import torso_crops

    full = Image.new("RGB", (2048, 1365), "white")
    # 50x the frame with its centre far outside: nothing to OCR, and no bomb
    absurd = Face((0.0, 0.0, 50.0, 50.0), 0.9, np.zeros(512, dtype=np.float32), 0.0)
    assert torso_crops(full, [absurd]) == []
    # The common case: a box reaching past the right edge, its centre inside the frame. The crop is
    # clipped to the photo rather than padded with black out to the box's own size.
    over = Face((0.5, 0.2, 1.6, 0.6), 0.9, np.zeros(512, dtype=np.float32), 0.0)
    crops = torso_crops(full, [over])
    assert len(crops) == 1 and crops[0].size[0] <= full.size[0] // 2  # thumbnailed to CROP_EDGE at most
