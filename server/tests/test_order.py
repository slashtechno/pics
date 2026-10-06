"""The order photos come in, as a pure function: `hub/photos/order.py`.

The burst rule is the interesting part — sorting rows by rating would scatter a burst's frames through
the list, and the grid collapses *consecutive* frames into one tile, so a burst has to sort as a unit.
"""

from pics.analysis.bursts import Burst
from pics.hub.photos.models import Photo
from pics.hub.photos.order import arrange


def photo(pid: int, rating: int) -> Photo:
    """A Photo with just what `arrange` reads: an id and its stars (never added to a database)."""
    return Photo(id=pid, rating=rating)


def test_best_first_leads_with_your_stars_then_capture_order():
    """Stars high to low, an unrated photo counting as 3, and ties read as the sequence they were shot in."""
    photos = [photo(1, 0), photo(2, 4), photo(3, 2), photo(4, 5), photo(5, 0)]
    assert [p.id for p in arrange(photos, "best")] == [4, 2, 1, 5, 3]
    assert [p.id for p in arrange(photos, "time")] == [1, 2, 3, 4, 5]


def test_a_burst_sorts_as_one_tile():
    """Photos 2 and 3 are a burst; the tile shows 3, so the burst is worth what 3 is worth — and its
    frames stay next to each other, in capture order, wherever the burst lands."""
    photos = [photo(1, 5), photo(2, 0), photo(3, 4), photo(4, 0)]
    bursts = [Burst(ids=[2, 3], best_id=3)]
    assert [p.id for p in arrange(photos, "best", bursts)] == [1, 2, 3, 4]

    # A burst with no stars in it counts as 3 like any unrated photo, at its first frame's place.
    photos = [photo(1, 3), photo(2, 0), photo(3, 0), photo(4, 0)]
    assert [p.id for p in arrange(photos, "best", [Burst(ids=[2, 3], best_id=3)])] == [1, 2, 3, 4]


def test_anything_that_is_not_a_known_sort_reads_as_capture_order():
    """A hand-edited database should read as an odd gallery, not a 500."""
    photos = [photo(1, 0), photo(2, 5)]
    assert [p.id for p in arrange(photos, "sharpest")] == [1, 2]
    assert [p.id for p in arrange(photos, "")] == [1, 2]
