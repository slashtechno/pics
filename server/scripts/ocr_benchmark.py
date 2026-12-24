"""Score jersey-number OCR on your own photos. Run from server/: uv run python scripts/ocr_benchmark.py [folder]

Name each photo after the numbers visible in it, separated by dashes: `72-53-75.JPG`. Photos whose
name has no digits are reported but not scored. The default folder, benchmark-photos/ in the repo root, is
gitignored: these are real people.
Timings are indicative: this decodes the full-size photo even when no face is found, which the importer skips.
"""

import re
import sys
import time
from pathlib import Path

from pics.analysis import faces
from pics.analysis.numbers import read_numbers
from pics.analysis.preview import load_working_image
from pics.config import models_dir


def main(folder: Path) -> None:
    hits = expected_total = false_total = 0
    for path in sorted(p for p in folder.iterdir() if p.suffix.lower() in {".jpg", ".jpeg"}):
        expected = set(re.findall(r"\d+", path.stem))
        start = time.perf_counter()
        img = load_working_image(path, None, None)
        found = faces.detect(img, models_dir())
        got = set(read_numbers(img, load_working_image(path, None, None, edge=None), found))
        seconds = time.perf_counter() - start
        if expected:
            hits += len(got & expected)
            expected_total += len(expected)
            false_total += len(got - expected)
            print(
                f"{path.name}: found {sorted(got & expected)}, missed {sorted(expected - got)}, "
                f"wrong {sorted(got - expected)} ({seconds:.1f}s)"
            )
        else:
            print(f"{path.name}: unlabelled, read {sorted(got)} ({seconds:.1f}s)")
    if expected_total:
        print(f"\nfound {hits}/{expected_total} numbers ({hits / expected_total:.0%}), {false_total} wrong")


if __name__ == "__main__":
    photos = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parents[2] / "benchmark-photos"
    if not photos.is_dir():
        raise SystemExit(f"no folder at {photos}\n\n{__doc__}")
    main(photos)
