import io
import re

import pytest
from PIL import Image

from proofs.hub.ingest.schemas import FileIn, PhotoIn

PUBLIC_PREFIXES = ("/api/auth/", "/api/share/")


def jpeg_bytes(color=(90, 90, 90)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, "JPEG")
    return buf.getvalue()


def register(hub, event_id, stem="DSC_1", sha="a", decision=None, kinds=("jpeg", "raw"), numbers=()):
    photo = PhotoIn(event_id=event_id, stem=stem, captured_at=None, camera="C", serial="1", camera_rating=2,
                    exposure="ok", mean_luma=100, sharpness=1, dhash=0, faces=[], numbers=list(numbers),
                    files=[FileIn(kind=k, name=f"{stem}.{k}", size=1, sha256=f"{sha}-{k}") for k in kinds])
    r = hub.post("/api/ingest/photos", data={"meta": photo.model_dump_json()},
                 files={"thumb": ("t.jpg", jpeg_bytes()), "large": ("l.jpg", jpeg_bytes())})
    assert r.status_code == 200, r.text
    pid = r.json()["photo_id"]
    if decision:
        hub.patch(f"/api/photos/{pid}", json={"decision": decision})
    return pid


@pytest.fixture
def event(hub):
    return hub.post("/api/events", json={"name": "Championship / game", "date": "2026-10-03"}).json()


def test_every_non_public_route_requires_login(anon):
    checked = 0
    for route, methods in anon.app.openapi()["paths"].items():
        if route.startswith(PUBLIC_PREFIXES):
            continue
        path = re.sub(r"\{[^}]+\}", "1", route)
        for method in methods:
            assert anon.request(method, path).status_code == 401, f"{method} {route} is open"
            checked += 1
    assert checked > 10


def test_login_cookie_grants_owner(anon):
    assert anon.post("/api/auth/login", json={"password": "nope"}).status_code == 401
    assert anon.post("/api/auth/login", json={"password": "owner-pw"}).status_code == 200
    assert anon.get("/api/events").status_code == 200


def test_event_folder_is_readable_and_unique(hub, event, cp_settings):
    assert event["folder"] == f"{cp_settings.root}/2026-10-03 Championship  game"
    again = hub.post("/api/events", json={"name": "Championship / game", "date": "2026-10-03"}).json()
    assert again["folder"].endswith(" 2")


def test_camera_rating_seeds_rating_and_duplicates_are_refused(hub, event):
    pid = register(hub, event["id"])
    photo = hub.get(f"/api/events/{event['id']}/photos").json()[0]
    assert (photo["id"], photo["rating"], photo["camera_rating"]) == (pid, 2, 2)
    known = hub.post("/api/ingest/known", json={"sha256": ["a-jpeg", "zzz"]}).json()
    assert [k["sha256"] for k in known] == ["a-jpeg"] and known[0]["uploaded"] is False
    photo = PhotoIn(event_id=event["id"], stem="X", captured_at=None, camera="", serial="", camera_rating=0,
                    exposure="ok", mean_luma=0, sharpness=0, dhash=0, faces=[], numbers=[],
                    files=[FileIn(kind="jpeg", name="X.jpg", size=1, sha256="a-jpeg")])
    r = hub.post("/api/ingest/photos", data={"meta": photo.model_dump_json()},
                 files={"thumb": ("t", jpeg_bytes()), "large": ("l", jpeg_bytes())})
    assert r.status_code == 409


def test_keep_jpeg_refused_without_a_jpeg(hub, event):
    pid = register(hub, event["id"], kinds=("raw",))
    assert hub.patch(f"/api/photos/{pid}", json={"decision": "keep_jpeg"}).status_code == 400
    hub.post("/api/photos/decision", json={"photo_ids": [pid], "decision": "keep_jpeg"})
    assert hub.get(f"/api/events/{event['id']}/photos").json()[0]["decision"] == "undecided"


def test_share_is_private_until_published(hub, anon, event):
    token = event["share_url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/share/{token}").status_code == 404
    hub.patch(f"/api/events/{event['id']}", json={"is_public": True})
    assert anon.get(f"/api/share/{token}").json()["photo_count"] == 0


def test_number_search_hides_rejects_and_tokens_are_scoped(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"is_public": True})
    register(hub, event["id"], stem="A", sha="a", numbers=["23"])
    register(hub, event["id"], stem="B", sha="b", numbers=["23"], decision="reject")
    token = event["share_url"].rsplit("/", 1)[1]
    found = anon.get(f"/api/share/{token}/search/number/23").json()["photos"]
    assert len(found) == 1
    view = anon.get(f"/api/share/{token}/photos/{found[0]['token']}/view")
    assert view.status_code == 200 and view.headers["content-type"] == "image/jpeg"

    other = hub.post("/api/events", json={"name": "Other", "date": "2026-10-04"}).json()
    hub.patch(f"/api/events/{other['id']}", json={"is_public": True})
    other_token = other["share_url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/share/{other_token}/photos/{found[0]['token']}/view").status_code == 404
    assert anon.get(f"/api/share/{token}/photos/1/view").status_code == 404  # raw ids don't work


def test_rotating_the_link_kills_the_old_one(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"is_public": True})
    old = event["share_url"].rsplit("/", 1)[1]
    new = hub.post(f"/api/events/{event['id']}/rotate-link").json()["share_url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/share/{old}").status_code == 404
    assert anon.get(f"/api/share/{new}").status_code == 200


def test_deleting_an_event_removes_rows_and_previews(hub, event, hub_settings):
    pid = register(hub, event["id"])
    preview_dir = hub_settings.data_dir / "previews" / str(pid)
    assert preview_dir.exists()
    assert hub.delete(f"/api/events/{event['id']}").status_code == 204
    assert not preview_dir.exists()
    assert hub.post("/api/ingest/known", json={"sha256": ["a-jpeg"]}).json() == []  # cascaded

