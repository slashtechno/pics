"""Which picture the analysis sees. Faces, numbers and sharpness are all measured from `load_working_image`, so
its choice (camera JPEG, else the JPEG embedded in the RAW) is pinned here before anything else is moved onto it."""

from pics.analysis.metadata import read_metadata
from pics.analysis.preview import LARGE_EDGE, load_working_image
from tests.conftest import make_photo, make_raw_for, needs_exiftool

CAMERA_RED = (200, 30, 30)
EMBEDDED_BLUE = (30, 30, 200)


def centre(img):
    return img.getpixel((img.width // 2, img.height // 2))


def near(pixel, colour):
    return all(abs(a - b) < 12 for a, b in zip(pixel, colour, strict=True))


def pair(tmp_path):
    """A red camera JPEG and a RAW whose embedded JPEG is blue, so the two can't be mistaken for each other."""
    jpeg = make_photo(tmp_path / "DSC_0001.JPG", color=CAMERA_RED, size=(3000, 2000))
    raw = make_raw_for(make_photo(tmp_path / "other" / "DSC_0001.JPG", color=EMBEDDED_BLUE, size=(3000, 2000)))
    return jpeg, raw, read_metadata([raw])[raw]


@needs_exiftool
def test_a_pair_is_seen_through_the_camera_jpeg(tmp_path):
    jpeg, raw, meta = pair(tmp_path)
    small = load_working_image(jpeg, raw, meta)
    full = load_working_image(jpeg, raw, meta, edge=None)
    assert near(centre(small), CAMERA_RED) and max(small.size) == LARGE_EDGE
    assert near(centre(full), CAMERA_RED) and full.size == (3000, 2000)


@needs_exiftool
def test_a_raw_only_photo_is_seen_through_its_embedded_jpeg(tmp_path):
    _, raw, meta = pair(tmp_path)
    img = load_working_image(None, raw, meta, edge=None)
    assert near(centre(img), EMBEDDED_BLUE) and img.size == (480, 320)


@needs_exiftool
def test_a_jpeg_only_photo_is_seen_through_the_jpeg(tmp_path):
    jpeg, _, _ = pair(tmp_path)
    assert near(centre(load_working_image(jpeg, None, None)), CAMERA_RED)
