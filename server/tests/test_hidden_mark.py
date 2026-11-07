"""The hidden ownership mark: embedding, reading back, and the guest-download route."""

import io

from PIL import Image

from pics.hub.share import hidden
from tests.conftest import textured_jpeg
from tests.helpers import register, store


def test_mark_survives_a_hash_reencode():
    payload = hidden.payload_for("Jo Photo")
    expected = [(payload, "ev"), (hidden.payload_for("Someone Else"), "other")]
    marked = hidden.match(hidden.embed(textured_jpeg(), payload), expected)
    assert marked == ("ev", "2048x1365", 0)  # no flipped bits: a plain re-save reads perfectly


def test_mark_survives_a_downscale_and_reencode():
    payload = hidden.payload_for("Jo Photo")
    expected = [(payload, "ev"), (hidden.payload_for("Someone Else"), "other")]
    img = Image.open(io.BytesIO(hidden.embed(textured_jpeg(), payload)))
    victim = img.resize((1080, round(img.height * 1080 / img.width)))  # what a socials re-upload does
    out = io.BytesIO()
    victim.save(out, "JPEG", quality=80)
    found = hidden.match(out.getvalue(), expected)
    assert found and found[0] == "ev" and found[2] <= hidden.MATCH_MAX_BITS


def test_an_unmarked_photo_never_matches():
    expected = [(hidden.payload_for("Jo Photo"), "ev")]
    assert hidden.match(textured_jpeg(), expected) is None


def test_a_forged_lookalike_payload_cannot_steal_the_match():
    payload = hidden.payload_for("Jo Photo")
    marked = hidden.embed(textured_jpeg(), payload)
    far = [(b"~" * 32, "fake"), (b"0" * 32, "other"), (payload, "ev")]
    assert hidden.match(marked, far) == ("ev", "2048x1365", 0)


def test_a_below_download_copy_holds_no_mark(hub, anon, event, storage, tmp_path):
    pid = register(hub, event["id"], shared=True)
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg())
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True, "hidden_mark": True})
    token = event["address"]
    photos = anon.get(f"/api/share/{token}/gallery").json()["photos"]
    view = anon.get(f"/api/share/{token}/photos/{photos[0]['token']}/view").content
    load = anon.get(f"/api/share/{token}/photos/{photos[0]['token']}/download").content
    payload = hidden.payload_for("Tester")
    assert hidden.match(view, [(payload, "ev")]) is None  # on-screen copies are not marked
    assert hidden.match(load, [(payload, "ev")]) is not None


def test_the_mark_says_the_artist_padded_and_refuses_what_cannot_fit():
    assert hidden.payload_for("  Jo  ") == b"Jo".ljust(hidden.PAYLOAD_LENGTH)
    for bad in ("", "  ", "x" * (hidden.PAYLOAD_LENGTH + 1), "é" * hidden.PAYLOAD_LENGTH):  # é is two bytes
        try:
            hidden.payload_for(bad)
        except hidden.MarkError:
            continue
        raise AssertionError(f"{bad!r} should not fit")


def test_turning_the_mark_on_or_renaming_the_artist_fails_loudly_when_it_cannot_say_it(hub, event):
    settings = hub.get("/api/settings").json()
    long_name = {**settings, "artist": "x" * 40}
    assert hub.put("/api/settings", json=long_name).status_code == 200  # no event marks yet: allowed
    assert hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": True}).status_code == 422
    hub.put("/api/settings", json=settings)
    assert hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": True}).status_code == 200
    assert hub.put("/api/settings", json=long_name).status_code == 422
