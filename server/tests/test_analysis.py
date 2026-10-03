from datetime import datetime, timedelta

from PIL import Image, ImageDraw, ImageFilter

from proofs.analysis.bursts import Frame, group
from proofs.analysis.files import find_pairs
from proofs.analysis.metadata import read_metadata
from proofs.analysis.numbers import read_numbers
from proofs.analysis.quality import measure
from tests.conftest import make_photo

T0 = datetime(2026, 10, 3, 12, 0, 0)


def frame(id, seconds, serial="A", dhash=0, sharpness=1.0):
    return Frame(id, serial, T0 + timedelta(seconds=seconds), dhash, sharpness)


def test_burst_groups_close_frames_and_picks_sharpest():
    bursts = group([frame(1, 0), frame(2, 0.2, sharpness=9), frame(3, 0.4), frame(4, 10)])
    assert [(b.ids, b.best_id) for b in bursts] == [([1, 2, 3], 2)]


def test_burst_splits_on_camera_scene_change_and_missing_time():
    frames = [frame(1, 0), frame(2, 0.2, serial="B"), frame(3, 0.4, dhash=(1 << 40) - 1),
              Frame(4, "A", None, 0, 1.0)]
    assert group(frames) == []


def test_exposure_flags():
    assert measure(Image.new("RGB", (200, 200), (5, 5, 5))).exposure == "under"
    assert measure(Image.new("RGB", (200, 200), (250, 250, 250))).exposure == "over"
    assert measure(Image.new("RGB", (200, 200), (120, 110, 100))).exposure == "ok"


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
