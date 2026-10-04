"""The hidden ownership mark: embedding, reading back, and the guest-download route."""

import io

import cv2
import numpy as np
from PIL import Image

from pics.hub.share import hidden
from tests.test_hub_api import register, store  # the shared helpers the event fixtures use


def textured_jpeg(width=2048, height=1365, quality=90):
    """A photo-like image at download size: full 0–255 contrast at many scales, like real luma.
    Generated, so tests don't depend on gitignored photos."""
    rng = np.random.default_rng(9)
    base = rng.random((height // 8, width // 8)).astype(np.float32)
    luma = cv2.resize(base, (width, height), interpolation=cv2.INTER_CUBIC)
    luma = 0.6 * luma + 0.4 * cv2.GaussianBlur(luma, (0, 0), 25)
    detail = cv2.resize(rng.random((height // 2, width // 2)).astype(np.float32), (width, height))
    y = np.clip((luma * 0.75 + detail * 0.25) * 255, 0, 255)
    cb = cv2.resize(rng.random((height // 16, width // 16)).astype(np.float32), (width, height), interpolation=cv2.INTER_CUBIC) * 80
    cr = cv2.resize(rng.random((height // 16, width // 16)).astype(np.float32), (width, height), interpolation=cv2.INTER_CUBIC) * 80
    rgb = cv2.cvtColor(np.stack([y, cb + 128, cr + 128], axis=2).astype(np.uint8), cv2.COLOR_YCrCb2RGB)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def test_mark_survives_a_hash_reencode():
    payload = hidden.payload_for(42, "2026-state-final")
    expected = [(payload, "ev"), (hidden.payload_for(3, "z"), "other")]
    marked = hidden.match(hidden.embed(textured_jpeg(), payload), expected)
    assert marked == ("ev", "2048x1365", 0)  # no flipped bits: a plain re-save reads perfectly


def test_mark_survives_an_instagram_style_downscale():
    payload = hidden.payload_for(42, "2026-state-final")
    expected = [(payload, "ev"), (hidden.payload_for(3, "z"), "other")]
    img = Image.open(io.BytesIO(hidden.embed(textured_jpeg(), payload)))
    victim = img.resize((1080, round(img.height * 1080 / img.width)))  # what Instagram serves
    out = io.BytesIO()
    victim.save(out, "JPEG", quality=80)
    found = hidden.match(out.getvalue(), expected)
    assert found and found[0] == "ev" and found[2] <= hidden.MATCH_MAX_BITS


def test_an_unmarked_photo_never_matches():
    expected = [(hidden.payload_for(1, "a"), "ev")]
    assert hidden.match(textured_jpeg(), expected) is None


def test_a_forged_lookalike_payload_cannot_steal_the_match():
    payload = hidden.payload_for(42, "2026-state-final")
    marked = hidden.embed(textured_jpeg(), payload)
    far = [("~" * 17, "fake"), ("0" * 17, "other"), (payload, "ev")]
    assert hidden.match(marked, far) == ("ev", "2048x1365", 0)


def test_a_below_download_copy_holds_no_mark(hub, anon, event, copyparty, tmp_path):
    pid = register(hub, event["id"], shared=True)
    store(hub, copyparty, tmp_path, event, pid, jpeg=textured_jpeg())
    hub.patch(f"/api/events/{event['id']}", json={"link_active": True, "gallery": True, "hidden_mark": True})
    token = event["share_url"].rsplit("/", 1)[1]
    photos = anon.get(f"/api/share/{token}/gallery").json()["photos"]
    view = anon.get(f"/api/share/{token}/photos/{photos[0]['token']}/view").content
    load = anon.get(f"/api/share/{token}/photos/{photos[0]['token']}/download").content
    payload = hidden.payload_for(event["id"], event["folder"])
    assert hidden.match(view, [(payload, "ev")]) is None  # on-screen copies are not marked
    assert hidden.match(load, [(payload, "ev")]) is not None