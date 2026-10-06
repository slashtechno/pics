"""The one definition of photo order, for the owner's grid and a guest's gallery.

`time` is capture order (also the fetch order: bursts are found by adjacency). `best` is stars high to
low (an unrated photo counts as 3, see `Photo.stars`), ties in capture order; a burst sorts as one unit by
its best frame so the grid's burst tile stays whole.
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
    stars = {p.id: p.stars for p in photos}
    key = {p.id: (-stars[p.id], position[p.id]) for p in photos}
    for b in bursts:
        first = min(position[i] for i in b.ids)
        key.update({i: (-max(stars[i] for i in b.ids), first) for i in b.ids})
    return sorted(photos, key=lambda p: (*key[p.id], position[p.id]))
