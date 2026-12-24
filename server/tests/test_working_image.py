"""Which picture the analysis sees. Faces, numbers and sharpness are all measured from `load_working_image`: the
camera JPEG, else the JPEG embedded in the RAW."""

from pics.analysis.metadata import read_metadata
from pics.analysis.preview import LARGE_EDGE, load_working_image
from tests.conftest import needs_exiftool
from tests.helpers import BLUE, RED, red_blue_pair


def centre(img):
    return img.getpixel((img.width // 2, img.height // 2))


def near(pixel, colour):
    return all(abs(a - b) < 12 for a, b in zip(pixel, colour, strict=True))


def pair(tmp_path):
    jpeg, raw = red_blue_pair(tmp_path, size=(3000, 2000))
    return jpeg, raw, read_metadata([raw])[raw]


@needs_exiftool
def test_a_pair_is_seen_through_the_camera_jpeg(tmp_path):
    jpeg, raw, meta = pair(tmp_path)
    small = load_working_image(jpeg, raw, meta)
    full = load_working_image(jpeg, raw, meta, edge=None)
    assert near(centre(small), RED) and max(small.size) == LARGE_EDGE
    assert near(centre(full), RED) and full.size == (3000, 2000)


@needs_exiftool
def test_a_raw_only_photo_is_seen_through_its_embedded_jpeg(tmp_path):
    _, raw, meta = pair(tmp_path)
    img = load_working_image(None, raw, meta, edge=None)
    assert near(centre(img), BLUE) and img.size == (480, 320)


@needs_exiftool
def test_a_jpeg_only_photo_is_seen_through_the_jpeg(tmp_path):
    jpeg, _, _ = pair(tmp_path)
    assert near(centre(load_working_image(jpeg, None, None)), RED)
