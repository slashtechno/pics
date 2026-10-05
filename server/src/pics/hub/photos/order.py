"""Photo order — one place, because "best first" has to mean the same thing to the owner's grid, a
guest's gallery, and anything added later.

Two orders, named once:

- `time` — capture order. Also the order everything is *fetched* in, because bursts are found by
  adjacency (analysis/bursts.py) and frames have to be handed over in the order they were shot.
- `best` — stars high to low, photos with no stars last, ties in capture order: the picks lead the
  gallery and the undecided tail reads as a sequence.

`best` is applied in Python rather than as `ORDER BY rating` for one reason: **a burst is one tile**.
Sorting rows by rating would scatter a burst's frames through the list, and the grid — which collapses
consecutive frames of a burst into a single tile — would quietly show them as separate tiles. So a
burst sorts as one unit, by its best frame: the frame whose stars the tile displays. Where bursts are
not tiles (a guest's gallery is flat) each photo sorts on its own.
"""

from typing import Literal

from pics.analysis.bursts import Burst
from pics.hub.photos.models import Photo

Sort = Literal["best", "time"]
SORTS: tuple[Sort, ...] = ("best", "time")
DEFAULT_SORT: Sort = "best"

# The fetch order: capture first, stem and id only so ties are deterministic.
CAPTURE_ORDER = (Photo.captured_at, Photo.stem, Photo.id)


def arrange(photos: list[Photo], sort: str, bursts: list[Burst] = ()) -> list[Photo]:
    """`photos` in CAPTURE_ORDER -> the order to show, with `bursts` kept whole when given.

    Anything that isn't a known sort falls back to capture order: a hand-edited database should read
    as an odd gallery, not a 500.
    """
    if sort != "best":
        return photos
    position = {p.id: i for i, p in enumerate(photos)}
    rating = {p.id: p.rating for p in photos}
    key = {p.id: (-rating[p.id], position[p.id]) for p in photos}
    for b in bursts:
        first = min(position[i] for i in b.ids)
        key.update({i: (-max(rating[i] for i in b.ids), first) for i in b.ids})
    return sorted(photos, key=lambda p: (*key[p.id], position[p.id]))
