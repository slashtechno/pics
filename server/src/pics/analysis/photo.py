"""Everything learned from one photo's picture: faces, jersey numbers, exposure, sharpness.

The importer and `pics reanalyze` both call this, so a stored photo and a freshly imported one are measured the same way.
"""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from pics.analysis import faces, numbers, quality
from pics.analysis.metadata import Metadata
from pics.analysis.preview import load_working_image


@dataclass
class PhotoAnalysis:
    image: Image.Image  # the upright working image the previews are cut from
    quality: quality.Quality
    faces: list[faces.Face]
    numbers: list[str]


def analyze_photo(jpeg: Path | None, raw: Path | None, raw_meta: Metadata | None, models_dir: Path) -> PhotoAnalysis:
    img = load_working_image(jpeg, raw, raw_meta)
    found = faces.detect(img, models_dir)
    q = quality.measure(img, [f.box for f in found])
    # Torso crops for jersey numbers need full resolution; skip that decode when there's nobody in frame
    full = load_working_image(jpeg, raw, raw_meta, edge=None) if found else None
    return PhotoAnalysis(img, q, found, numbers.read_numbers(img, full, found))
