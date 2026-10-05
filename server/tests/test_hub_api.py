import io
import re
import zipfile
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image

from pics.copyparty import join
from pics.hub.app import create_guest_app
from pics.hub.app import PUBLIC_API_PREFIXES as PUBLIC_PREFIXES
from pics.hub.ingest.schemas import FileIn, PhotoIn
from pics.hub.trash.plan import trash_path
from tests.conftest import OWNER_PW, textured_jpeg


def jpeg_bytes(color=(90, 90, 90)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, "JPEG")
    return buf.getvalue()


def register(hub, event_id, stem="DSC_1", sha="a", decision=None, kinds=("jpeg", "raw"), numbers=(), shared=False, preview=(90, 90, 90)):
    photo = PhotoIn(
        event_id=event_id,
        stem=stem,
        captured_at=None,
        camera="C",
        serial="1",
        camera_rating=2,
        exposure="ok",
        mean_luma=100,
        sharpness=1,
        dhash=0,
        faces=[],
        numbers=list(numbers),
        files=[FileIn(kind=k, name=f"{stem}.{k}", size=1, sha256=f"{sha}-{k}") for k in kinds],
    )
    r = hub.post(
        "/api/ingest/photos",
        data={"meta": photo.model_dump_json()},
        files={"thumb": ("t.jpg", jpeg_bytes(preview)), "large": ("l.jpg", jpeg_bytes(preview))},
    )
    assert r.status_code == 200, r.text
    pid = r.json()["photo_id"]
    if decision or shared:
        assert hub.patch(f"/api/photos/{pid}", json={"decision": decision, "shared": shared}).status_code == 204
    return pid


def test_one_address_that_a_name_can_take_over(hub, anon, event):
    """One address per event: random when created, replaced by a name the owner picks — and the value
    it used to be stays reachable as an alias, so a link already handed out doesn't die by accident."""
    original = event["address"]
    assert event["share_url"].endswith(f"/e/{original}")

    edited = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "address": "finals"}).json()
    assert edited["address"] == "finals" and edited["share_url"].endswith("/e/finals")
    assert edited["aliases"] == original  # the old address is still an address
    for address in ("finals", original):  # both resolve to the same event
        assert anon.get(f"/api/share/{address}").json()["name"] == event["name"]

    # Removing the alias is how a link is revoked
    gone = hub.patch(f"/api/events/{event['id']}", json={"aliases": ""}).json()
    assert gone["aliases"] == "" and anon.get(f"/api/share/{original}").status_code == 404
    assert anon.get("/api/share/finals").status_code == 200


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
    assert anon.post("/api/auth/login", json={"password": OWNER_PW}).status_code == 200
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
    photo = PhotoIn(
        event_id=event["id"],
        stem="X",
        captured_at=None,
        camera="",
        serial="",
        camera_rating=0,
        exposure="ok",
        mean_luma=0,
        sharpness=0,
        dhash=0,
        faces=[],
        numbers=[],
        files=[FileIn(kind="jpeg", name="X.jpg", size=1, sha256="a-jpeg")],
    )
    r = hub.post(
        "/api/ingest/photos",
        data={"meta": photo.model_dump_json()},
        files={"thumb": ("t", jpeg_bytes()), "large": ("l", jpeg_bytes())},
    )
    assert r.status_code == 409


def test_a_keep_needs_the_file_it_keeps(hub, event):
    raw_only = register(hub, event["id"], stem="R", sha="r", kinds=("raw",))
    jpeg_only = register(hub, event["id"], stem="J", sha="j", kinds=("jpeg",))
    assert hub.patch(f"/api/photos/{jpeg_only}", json={"decision": "keep_raw"}).status_code == 400
    pid = raw_only
    assert hub.patch(f"/api/photos/{pid}", json={"decision": "keep_jpeg"}).status_code == 400
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "decision": "keep_jpeg"}).json()["skipped"] == 1
    assert {p["decision"] for p in hub.get(f"/api/events/{event['id']}/photos").json()} == {"undecided"}


def test_share_is_private_until_published(hub, anon, event):
    token = event["share_url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/share/{token}").status_code == 404
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    assert anon.get(f"/api/share/{token}").json()["photo_count"] == 0
    register(hub, event["id"])
    assert anon.get(f"/api/share/{token}").json()["photo_count"] == 0  # imported is not shared


def test_only_explicitly_shared_photos_are_findable(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    register(hub, event["id"], stem="A", sha="a", numbers=["23"], shared=True)
    register(hub, event["id"], stem="B", sha="b", numbers=["23"])  # kept, but never shared
    rejected = register(hub, event["id"], stem="C", sha="c", numbers=["23"], shared=True)
    hub.patch(f"/api/photos/{rejected}", json={"decision": "reject"})  # rejecting unshares
    assert hub.patch(f"/api/photos/{rejected}", json={"shared": True}).status_code == 400
    token = event["share_url"].rsplit("/", 1)[1]
    found = anon.get(f"/api/share/{token}/search/number/23").json()["photos"]
    assert len(found) == 1
    view = anon.get(f"/api/share/{token}/photos/{found[0]['token']}/view")
    assert view.status_code == 200 and view.headers["content-type"] == "image/jpeg"

    other = hub.post("/api/events", json={"name": "Other", "date": "2026-10-04"}).json()
    hub.patch(f"/api/events/{other['id']}", json={"visibility": "link"})
    other_token = other["share_url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/share/{other_token}/photos/{found[0]['token']}/view").status_code == 404
    assert anon.get(f"/api/share/{token}/photos/1/view").status_code == 404  # raw ids don't work


def test_gallery_lists_only_shared_photos_and_only_when_on(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    register(hub, event["id"], stem="A", sha="a", shared=True)
    register(hub, event["id"], stem="B", sha="b")
    token = event["share_url"].rsplit("/", 1)[1]
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404
    hub.patch(f"/api/events/{event['id']}", json={"gallery": True})
    assert len(anon.get(f"/api/share/{token}/gallery").json()["photos"]) == 1


def test_downloads_are_reduced_unless_turned_off(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    assert event["reduce_downloads"] is True  # on by default, so it can't be forgotten
    register(hub, event["id"], numbers=["7"], shared=True)
    token = event["share_url"].rsplit("/", 1)[1]
    photo = anon.get(f"/api/share/{token}/search/number/7").json()["photos"][0]["token"]
    assert anon.get(f"/api/share/{token}/photos/{photo}/view").status_code == 200


def test_a_new_random_address_keeps_the_old_one_as_an_alias(hub, anon, event):
    """Nothing already handed out dies by pressing the button: the previous address becomes an alias,
    and deleting that alias is what revokes it."""
    first = event["address"]
    second = hub.post(f"/api/events/{event['id']}/new-address").json()
    assert second["address"] != first and second["aliases"] == first
    assert anon.get(f"/api/share/{first}").status_code == 404  # still private, so nothing resolves yet

    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    assert anon.get(f"/api/share/{first}").status_code == 200
    assert anon.get(f"/api/share/{second['address']}").status_code == 200

    hub.patch(f"/api/events/{event['id']}", json={"aliases": ""})
    assert anon.get(f"/api/share/{first}").status_code == 404  # revoked, on purpose
    assert anon.get(f"/api/share/{second['address']}").status_code == 200


def test_deleting_a_gallery_needs_the_name_and_hides_it_with_grace(hub, event, copyparty, tmp_path, hub_settings):
    pid = register(hub, event["id"])
    store(hub, copyparty, tmp_path, event, pid)  # both files land on the photos volume
    preview_dir = hub_settings.data_dir / "previews" / str(pid)
    assert preview_dir.exists()

    r = hub.delete(f"/api/events/{event['id']}", params={"confirmed": "wrong name"})
    assert r.status_code == 400 and event["name"] in r.json()["detail"]

    r = hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    assert r.status_code == 200, r.text
    assert r.json() == {"moved": 2, "left": 0, "errors": []}
    assert copyparty.list_files(event["folder"]) == []  # gone from the photos volume
    assert hub.get("/api/trash").json()["file_count"] == 2  # waiting in the trash, with its grace
    assert preview_dir.exists()  # previews live until the purge finishes the gallery off
    assert hub.get(f"/api/events/{event['id']}/photos").status_code == 404  # hidden from the owner
    assert hub.get("/api/events").json() == []  # and from the list
    assert hub.post("/api/ingest/known", json={"sha256": ["a-jpeg", "a-raw"]}).json()  # rows wait, not cascaded


def test_restoring_a_deleted_gallery_brings_its_kept_files_back(hub, event, copyparty, tmp_path):

    pid = register(hub, event["id"], decision="keep_jpeg")  # the RAW would be trashed by the decision
    store(hub, copyparty, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})

    out = hub.post(f"/api/events/{event['id']}/restore").json()
    assert out["id"] == event["id"]
    states = {f["kind"]: f["state"] for p in hub.get(f"/api/events/{event['id']}/photos").json() for f in p["files"]}
    assert states == {"jpeg": "present", "raw": "trashed"}  # the decision decides what comes back
    assert [e["id"] for e in hub.get("/api/events").json()] == [event["id"]]  # visible again


def test_the_purge_finishes_a_deleted_gallery(hub, event, copyparty, tmp_path, hub_settings):

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from pics.hub.db import make_engine
    from pics.hub.deps import Previews
    from pics.hub.events.models import Event
    from pics.hub.photos.models import Photo
    from pics.hub.trash.purge import forget_finished_galleries, purge, trashed

    pid = register(hub, event["id"])
    store(hub, copyparty, tmp_path, event, pid)
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})

    db = Session(bind=make_engine(hub_settings.data_dir), expire_on_commit=False)
    event_row = db.scalar(select(Event).where(Event.id == event["id"]))
    assert event_row.deleted  # the flag is what keeps strangers out (plus visibility=private now)

    # grace ends: the purge takes the files, then forget_finished_galleries drops the rows
    purge(db, copyparty, Previews(hub_settings.data_dir), trashed(db))
    forget_finished_galleries(db, Previews(hub_settings.data_dir))
    assert db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event["id"])) == 0
    db.commit()

    assert hub.get("/api/trash").json()["file_count"] == 0
    assert hub.get(f"/api/events/{event['id']}/photos").status_code == 404


def test_deleting_while_still_uploading_is_refused(hub, event):
    register(hub, event["id"])  # never reported uploaded: pending files would be orphaned on the NAS
    r = hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    assert r.status_code == 409 and "still uploading" in r.json()["detail"]


def store(hub, copyparty, tmp_path, event, pid, color=(90, 90, 90), jpeg=None):
    """Put each of the photo's files on the NAS and report it uploaded, like the importer does."""
    photo = next(p for p in hub.get(f"/api/events/{event['id']}/photos").json() if p["id"] == pid)
    paths = {}
    for f in photo["files"]:
        local = tmp_path / f["name"]
        local.write_bytes(jpeg or (jpeg_bytes(color)))
        paths[f["kind"]] = copyparty.upload(local, join(event["folder"], f["name"])).path
        assert hub.post(f"/api/ingest/files/{f['id']}/uploaded", json={"path": paths[f["kind"]]}).status_code == 204
    return paths


def test_apply_finishes_a_move_that_happened_before_the_crash(hub, event, copyparty, tmp_path, cp_settings):
    pid = register(hub, event["id"], decision="keep_jpeg")
    paths = store(hub, copyparty, tmp_path, event, pid)
    raw = next(f for f in hub.get(f"/api/events/{event['id']}/photos").json()[0]["files"] if f["kind"] == "raw")
    # The NAS move happened, then the hub died before recording it
    copyparty.move(
        paths["raw"],
        trash_path(cp_settings.root, cp_settings.trash_root, SimpleNamespace(id=raw["id"], path=paths["raw"])),
    )

    result = hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1}).json()
    assert result == {"trashed": 1, "restored": 0, "errors": []}
    assert hub.get("/api/trash").json()["file_count"] == 1


def test_export_one_and_many(hub, event, copyparty, tmp_path):
    good = register(hub, event["id"], stem="GOOD", sha="g", kinds=("jpeg",))
    meh = register(hub, event["id"], stem="MEH", sha="m", kinds=("jpeg",))
    bad = register(hub, event["id"], stem="BAD", sha="b", kinds=("jpeg",), decision="reject")
    for pid in (good, meh, bad):
        store(hub, copyparty, tmp_path, event, pid)
    hub.patch(f"/api/photos/{good}", json={"rating": 5})
    hub.patch(f"/api/photos/{meh}", json={"rating": 1})

    assert hub.get(f"/api/photos/{good}/export/full").content == jpeg_bytes()  # the camera file, untouched
    small = Image.open(io.BytesIO(hub.get(f"/api/photos/{good}/export/small").content))
    assert small.size == (64, 48) and not small.getexif().get(0x8825)  # never upscaled, no GPS tag
    assert hub.get(f"/api/photos/{bad}/export/full").status_code == 404

    z = hub.get(f"/api/events/{event['id']}/export", params={"target": "full", "min_rating": 4})
    assert z.headers["content-disposition"].endswith('.zip"')
    assert zipfile.ZipFile(io.BytesIO(z.content)).namelist() == ["GOOD.jpg"]
    z = hub.get(f"/api/events/{event['id']}/export", params={"target": "small"})
    assert sorted(zipfile.ZipFile(io.BytesIO(z.content)).namelist()) == ["GOOD.jpg", "MEH.jpg"]  # BAD is rejected
    assert (
        hub.get(
            f"/api/events/{event['id']}/export", params={"target": "full", "min_rating": 5, "ids": str(meh)}
        ).status_code
        == 404
    )


def test_dropping_pending_uploads(hub, event, copyparty, tmp_path):
    register(hub, event["id"])  # registered, never uploaded: the crashed-and-not-resuming case
    r = hub.delete(f"/api/events/{event['id']}/pending")
    assert r.status_code == 200, r.text
    assert r.json() == {"adopted": 0, "dropped_files": 2, "dropped_photos": 1, "event_gone": True}
    assert hub.get("/api/events").json() == []  # the now-empty event went too
    assert hub.delete(f"/api/events/{event['id']}/pending").status_code == 404


def test_dropping_pending_keeps_photos_that_have_files(hub, event, copyparty, tmp_path):
    pid = register(hub, event["id"], decision="keep_both", kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, pid)  # the JPEG arrived
    # the late-file seam: a RAW the pair gained later, waiting for its upload
    r = hub.post(
        f"/api/ingest/photos/{pid}/files",
        json=[{"kind": "raw", "name": "late-arrived.NEF", "size": 1, "sha256": "late-arrived"}],
    )
    assert r.status_code == 200, r.text
    out = hub.delete(f"/api/events/{event['id']}/pending").json()
    assert out == {"adopted": 0, "dropped_files": 1, "dropped_photos": 0, "event_gone": False}
    names = {f["name"] for f in hub.get(f"/api/events/{event['id']}/photos").json()[0]["files"]}
    assert names == {"DSC_1.jpeg"}  # the photo keeps what arrived


def test_a_zip_survives_a_photo_that_is_still_uploading(hub, event, copyparty, tmp_path):
    register(hub, event["id"], stem="WAIT", sha="w", kinds=("jpeg",))  # never reported uploaded
    on_nas = register(hub, event["id"], stem="HERE", sha="h", kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, on_nas)
    z = hub.get(f"/api/events/{event['id']}/export", params={"target": "full"})
    assert z.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert names == ["HERE.jpg"]  # the pending one is skipped, not a truncated zip
    assert "WAIT.jpg" not in names


def test_mark_uploaded_is_idempotent_and_cleans_trash_fields(hub, event, copyparty, tmp_path):
    register(hub, event["id"], stem="IDEM", sha="i", decision="keep_both")
    pid = [p["id"] for p in hub.get(f"/api/events/{event['id']}/photos").json() if p["stem"] == "IDEM"][0]
    files = [f for p in hub.get(f"/api/events/{event['id']}/photos").json() if p["id"] == pid for f in p["files"]]
    fid = files[0]["id"]
    assert hub.post(f"/api/ingest/files/{fid}/uploaded", json={"path": "/photos/ev/IDEM.jpg"}).status_code == 204
    assert hub.post(f"/api/ingest/files/{fid}/uploaded", json={"path": "/photos/ev/IDEM.jpg"}).status_code == 204


def test_small_export_carries_the_hidden_mark(hub, event, copyparty, tmp_path):
    from pics.hub.share import hidden

    pid = register(hub, event["id"], stem="MARKED", sha="mk", shared=False)
    store(hub, copyparty, tmp_path, event, pid, jpeg=textured_jpeg())
    hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": True})
    payload = hidden.payload_for(event["id"], event["folder"])
    expected = [(payload, "event"), (hidden.payload_for(999, "elsewhere"), "other")]
    one = hub.get(f"/api/photos/{pid}/export/small").content
    assert hidden.match(one, expected) is not None  # the owner's small export carries the mark too
    full_untouched = hub.get(f"/api/photos/{pid}/export/full").content == textured_jpeg()  # full stays untouched
    assert full_untouched
    ids = str(pid)
    z = zipfile.ZipFile(io.BytesIO(hub.get(f"/api/events/{event['id']}/export", params={"target": "small", "ids": ids}).content))
    assert hidden.match(z.read("MARKED.jpg"), expected) is not None  # zip entries carry it as well
    hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": False})
    assert hidden.match(hub.get(f"/api/photos/{pid}/export/small").content, expected) is None  # off again


def test_full_zips_carry_the_raf_but_small_ones_dont(hub, event, copyparty, tmp_path):
    register(hub, event["id"], stem="PAIR", sha="pf")  # jpeg + raw
    store(hub, copyparty, tmp_path, event, pid := next(p["id"] for p in hub.get(
        f"/api/events/{event['id']}/photos").json()))
    ids = str(pid)
    full = zipfile.ZipFile(io.BytesIO(hub.get(f"/api/events/{event['id']}/export", params={"target": "full", "ids": ids}).content))
    assert full.namelist() == ["PAIR.jpg", "raw/PAIR.raw"], full.namelist()
    small = zipfile.ZipFile(io.BytesIO(hub.get(f"/api/events/{event['id']}/export", params={"target": "small", "ids": ids}).content))
    assert small.namelist() == ["PAIR.jpg"]


def test_visibility_law_private_link_discoverable(hub, anon, event, copyparty, tmp_path):
    """The whole access model, state by state: one address, plus every address it used to have; only
    the home page listing cares about `discoverable`."""
    token = event["address"]
    pid = register(hub, event["id"], stem="ST", sha="st", shared=True)
    store(hub, copyparty, tmp_path, event, pid, jpeg=textured_jpeg())

    # private: even a valid address and a shared photo show nothing
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "private"})
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404

    # link: the address works, whatever it is now
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True})
    assert len(anon.get(f"/api/share/{token}/gallery").json()["photos"]) == 1
    hub.patch(f"/api/events/{event['id']}", json={"address": "championship-2026"})
    assert len(anon.get("/api/share/championship-2026/gallery").json()["photos"]) == 1
    assert anon.get(f"/api/share/{token}/gallery").status_code == 200  # renamed: the old one is an alias
    assert anon.get("/api/discoverable").json() == []  # link-only is not listed

    # discoverable: the same address, plus the home page listing
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "discoverable"})
    listed = anon.get("/api/discoverable").json()
    assert [d["address"] for d in listed] == ["championship-2026"] and listed[0]["photos"] == 1
    assert listed[0]["cover"]

    # renaming again keeps both earlier addresses reachable, and an alias can be dropped
    hub.patch(f"/api/events/{event['id']}", json={"address": "state-finals"})
    for address in ("state-finals", "championship-2026", token):
        assert anon.get(f"/api/share/{address}/gallery").status_code == 200
    hub.patch(f"/api/events/{event['id']}", json={"aliases": "championship-2026"})  # drop the random one
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404

    # an event with no name of its own is still listed: the address is whatever it has
    other = hub.post("/api/events", json={"name": "Championship / game 2", "date": "2026-10-03"}).json()
    assert other["address"] and other["aliases"] == ""
    other = hub.patch(
        f"/api/events/{other['id']}", json={"visibility": "discoverable", "gallery": True}
    ).json()
    assert other["share_url"].endswith(f"/e/{other['address']}")  # the listed link is the address
    hub.patch(f"/api/events/{other['id']}", json={"visibility": "link"})  # unlisting keeps the address

    # uniqueness and characters: one namespace for addresses and aliases of every event
    assert hub.patch(f"/api/events/{other['id']}", json={"address": "state-finals"}).status_code == 409
    assert hub.patch(f"/api/events/{other['id']}", json={"address": "bad name!"}).status_code == 422
    assert hub.patch(f"/api/events/{other['id']}", json={"aliases": "state-finals"}).status_code == 409

    # private again: every address dies
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "private"})
    assert anon.get("/api/share/state-finals/gallery").status_code == 404
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404
    assert anon.get("/api/discoverable").json() == []


def _thumb_color(anon, address, token):
    """What the guest's thumbnail shows, so a test can say *which* photo a signed token is."""
    r = anon.get(f"/api/share/{address}/photos/{token}/thumb")
    assert r.status_code == 200, r.text
    return Image.open(io.BytesIO(r.content)).convert("RGB").getpixel((0, 0))


def _is_red(color):
    return color[0] > color[1] + 40


def test_the_cover_is_a_photo_guests_may_see(hub, anon, event, copyparty, tmp_path):
    """One rule, one picture, the same for the dashboard and for the home page: the photo the owner
    picked if guests may see it, else the event's newest one they may see."""
    first = register(hub, event["id"], stem="FIRST", sha="cover1", shared=True, preview=(220, 30, 30))
    second = register(hub, event["id"], stem="SECOND", sha="cover2", shared=True, preview=(30, 220, 30))
    newest = register(hub, event["id"], stem="NEWEST", sha="cover3", preview=(30, 30, 220))
    for pid in (first, second, newest):
        store(hub, copyparty, tmp_path, event, pid)
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "discoverable"}).json()["address"]

    def cover_color():
        token = anon.get("/api/discoverable").json()[0]["cover"]
        return _thumb_color(anon, address, token)

    # the newest photo isn't shared, so it isn't the cover: the newest one a guest may see is
    out = hub.get(f"/api/events/{event['id']}").json()
    assert out["cover_photo_id"] is None and out["cover"] == second
    assert not _is_red(cover_color())
    refused = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": newest})
    assert refused.status_code == 422 and "share it first" in refused.json()["detail"]

    # picked: that photo, on the dashboard card and on the home page alike
    out = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first}).json()
    assert out["cover_photo_id"] == first and out["cover"] == first
    assert _is_red(cover_color())

    # unsharing it — or rejecting it, singly or in bulk — hands the choice back to the event
    hub.patch(f"/api/photos/{first}", json={"shared": False})
    assert hub.get(f"/api/events/{event['id']}").json()["cover_photo_id"] is None
    assert not _is_red(cover_color())
    hub.patch(f"/api/photos/{first}", json={"shared": True})
    hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first})
    hub.patch(f"/api/photos/{first}", json={"decision": "reject"})
    assert hub.get(f"/api/events/{event['id']}").json()["cover_photo_id"] is None
    hub.patch(f"/api/photos/{first}", json={"decision": "keep_both", "shared": True})
    hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first})
    hub.post("/api/photos/bulk", json={"photo_ids": [first], "shared": False})
    assert hub.get(f"/api/events/{event['id']}").json()["cover_photo_id"] is None

    # and explicitly: back to the event's own choice
    hub.patch(f"/api/photos/{first}", json={"shared": True})
    hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first})
    out = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": 0}).json()
    assert out["cover_photo_id"] is None and out["cover"] == second


def test_an_event_with_nothing_to_show_is_not_listed(hub, anon, event, copyparty, tmp_path):
    """Nothing shared is nothing to show: no cover, and no entry on the home page — a stranger would
    land on an empty event. It appears the moment a photo is shared, and goes again if that photo is
    rejected."""
    pid = register(hub, event["id"], stem="ALONE", sha="alone", shared=False)
    store(hub, copyparty, tmp_path, event, pid)
    out = hub.patch(f"/api/events/{event['id']}", json={"visibility": "discoverable"}).json()
    assert out["cover"] is None and out["cover_photo_id"] is None
    assert anon.get("/api/discoverable").json() == []

    hub.patch(f"/api/photos/{pid}", json={"shared": True, "decision": "keep_both"})
    listed = anon.get("/api/discoverable").json()
    assert [d["address"] for d in listed] == [out["address"]] and listed[0]["photos"] == 1
    assert listed[0]["cover"] and hub.get(f"/api/events/{event['id']}").json()["cover"] == pid

    hub.patch(f"/api/photos/{pid}", json={"decision": "reject"})
    assert anon.get("/api/discoverable").json() == []


def test_a_cover_has_to_be_a_photo_of_its_own_event(hub, anon, event):
    """The pick is scoped to the event: another event's photo, or one that doesn't exist, is refused."""
    mine = register(hub, event["id"], stem="MINE", sha="mine-cover", shared=True)
    other = hub.post("/api/events", json={"name": "Other", "date": "2026-10-03"}).json()
    theirs = register(hub, other["id"], stem="THEIRS", sha="theirs-cover", shared=True)

    refused = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": theirs})
    assert refused.status_code == 422 and "isn't in this event" in refused.json()["detail"]
    assert hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": 99999}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": mine}).status_code == 200
    assert hub.get(f"/api/events/{event['id']}").json()["cover"] == mine


def test_the_profile_endpoint_tells_guests_who_to_credit(hub):
    """On the public surface, where the home page lives."""
    from fastapi.testclient import TestClient

    from pics.hub.app import create_guest_app

    guest = TestClient(create_guest_app(hub.app))
    body = guest.get("/api/profile").json()
    assert body["website"]["display"] == "example.com" and body["website"]["url"].startswith("https://")
    assert body["instagram"]["display"] == "@tester" and "instagram.com/" in body["instagram"]["url"]


def test_the_forget_adopts_files_that_landed_on_the_nas(hub, event, copyparty, tmp_path):
    """The owner's report: 'pending' was never proof of absence. A RAW uploaded but never marked —
    because the importer crashed between the upload and the mark — must be adopted, not forgotten."""

    pid = register(hub, event["id"], stem="HALF", sha="hx")
    files = [f for p in hub.get(f"/api/events/{event['id']}/photos").json() if p["id"] == pid for f in p["files"]]
    jpeg = next(f for f in files if f["kind"] == "jpeg")
    raw = next(f for f in files if f["kind"] == "raw")
    # upload and mark the JPEG properly; upload the RAW but crash before the mark
    local = tmp_path / "HALF.jpg"
    local.write_bytes(jpeg_bytes())
    jpeg_path = copyparty.upload(local, join(event["folder"], jpeg["name"])).path
    local2 = tmp_path / "HALF.raw"
    local2.write_bytes(b".")  # the row was registered as 1 byte, and size is part of the match
    copyparty.upload(local2, join(event["folder"], raw["name"]))
    hub.post(f"/api/ingest/files/{jpeg['id']}/uploaded", json={"path": jpeg_path})

    forecast = hub.get(f"/api/events/{event['id']}/pending").json()
    assert forecast == {"arrived": 1, "forgotten": 0, "doomed": []}  # the RAW is on the NAS: kept

    out = hub.delete(f"/api/events/{event['id']}/pending").json()
    assert out == {"adopted": 1, "dropped_files": 0, "dropped_photos": 0, "event_gone": False}
    row = [p for p in hub.get(f"/api/events/{event['id']}/photos").json() if p["id"] == pid][0]
    rawf = next(f for f in row["files"] if f["kind"] == "raw")
    assert rawf["state"] == "present"  # on the NAS, and now the hub knows it


def test_the_forget_names_photos_it_would_delete_entirely(hub, event, copyparty, tmp_path):
    event2 = hub.post("/api/events", json={"name": "Doomed", "date": "2026-10-03"}).json()
    register(hub, event2["id"], stem="GONE", sha="gz")  # nothing ever arrived
    out = hub.delete(f"/api/events/{event2['id']}/pending").json()
    assert out == {"adopted": 0, "dropped_files": 2, "dropped_photos": 1, "event_gone": True}
    assert hub.get(f"/api/events/{event2['id']}/pending").status_code == 404  # gone entirely, event with it


def test_the_grid_leads_with_your_stars_and_can_be_asked_for_capture_order(hub, event):
    """The order a gallery opens in is the event's setting (best first unless told otherwise) and the
    grid may ask for the other one for the visit; unrated photos keep capture order either way."""
    register(hub, event["id"], stem="DSC_1", sha="ord1")
    second = register(hub, event["id"], stem="DSC_2", sha="ord2")
    third = register(hub, event["id"], stem="DSC_3", sha="ord3")
    hub.patch(f"/api/photos/{third}", json={"rating": 5})
    hub.patch(f"/api/photos/{second}", json={"rating": 3})

    def stems(**params):
        listed = hub.get(f"/api/events/{event['id']}/photos", params=params).json()
        return [p["stem"] for p in listed]

    assert hub.get(f"/api/events/{event['id']}").json()["sort"] == "best"
    assert stems() == ["DSC_3", "DSC_2", "DSC_1"]
    assert stems(sort="time") == ["DSC_1", "DSC_2", "DSC_3"]

    hub.patch(f"/api/events/{event['id']}", json={"sort": "time"})
    assert stems() == ["DSC_1", "DSC_2", "DSC_3"]  # the event's own choice is the default
    assert stems(sort="best") == ["DSC_3", "DSC_2", "DSC_1"]


def test_a_sort_the_server_does_not_know_is_refused(hub, event):
    assert hub.patch(f"/api/events/{event['id']}", json={"sort": "sharpest"}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"sort": "time"}).status_code == 200


_SEEDED_COLORS = {(220, 30, 30): "red", (30, 220, 30): "green", (30, 30, 220): "blue"}


def _color_name(color):
    """Which photo a guest thumbnail shows. JPEG shifts every channel by a point or two, so compare."""
    return _SEEDED_COLORS[min(_SEEDED_COLORS, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, color)))]


def test_a_guest_gallery_is_in_the_events_order_whatever_they_ask_for(hub, anon, event, copyparty, tmp_path):
    """The owner's setting is the order guests get. They are never told how it was sorted, and asking
    for another order does nothing: a gallery arrives sorted, and the stars behind it stay yours."""
    one = register(hub, event["id"], stem="DSC_1", sha="gal1", shared=True, preview=(220, 30, 30))
    two = register(hub, event["id"], stem="DSC_2", sha="gal2", shared=True, preview=(30, 220, 30))
    three = register(hub, event["id"], stem="DSC_3", sha="gal3", shared=True, preview=(30, 30, 220))
    for pid in (one, two, three):
        store(hub, copyparty, tmp_path, event, pid)
    hub.patch(f"/api/photos/{three}", json={"rating": 5})
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]

    def order(**params):
        listed = anon.get(f"/api/share/{address}/gallery", params=params).json()["photos"]
        return [_color_name(_thumb_color(anon, address, p["token"])) for p in listed]

    assert order() == ["blue", "red", "green"]  # the starred one leads, the rest in capture order
    assert order(sort="time") == ["blue", "red", "green"]  # no parameter gets a guest another order
    assert anon.get(f"/api/share/{address}").json() == {
        "name": event["name"],
        "date": event["date"],
        "photo_count": 3,
        "gallery": True,
        "has_numbers": False,
        "notice": "",
    }  # nothing here says how it was sorted, or what you starred

    hub.patch(f"/api/events/{event['id']}", json={"sort": "time"})
    assert order() == ["red", "green", "blue"]  # what the owner chose is what everyone gets


def test_the_notice_is_rendered_for_guests_and_nothing_tag_shaped_survives(hub, anon, event):
    """The owner types markdown and gets it back untouched; guests get the subset — and no tag anyone
    typed, whatever it was. This is the one piece of owner text a guest's page draws as markup."""
    typed = "**Free to use** with credit\n<script>alert(1)</script> at instagram.com/you\n[me](javascript:alert(1))"
    out = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "notice": typed}).json()
    assert out["notice"] == typed  # the editor gets back exactly what was typed

    rendered = anon.get(f"/api/share/{out['address']}").json()["notice"]
    assert "<strong>Free to use</strong>" in rendered
    assert "<br" in rendered  # a newline stays a line
    assert '<a href="http://instagram.com/you"' in rendered  # a bare address is a link
    assert "<script" not in rendered  # not a tag
    assert "&lt;script&gt;" in rendered  # escaped: it reads as the text it is
    assert 'href="javascript:' not in rendered  # a link that tried to be script isn't a link

    hub.patch(f"/api/events/{event['id']}", json={"notice": ""})
    assert anon.get(f"/api/share/{out['address']}").json()["notice"] == ""


def test_a_notice_longer_than_the_limit_is_refused(hub, event):
    assert hub.patch(f"/api/events/{event['id']}", json={"notice": "x" * 601}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"notice": "x" * 600}).status_code == 200


def test_a_whole_wifi_can_read_a_gallery_but_not_scrape_downloads(hub, anon, event, copyparty, tmp_path):
    """One public IP is a whole room. Reading is free — hundreds of thumbnails in a row are fine — and
    the one thing that costs a render per call is the thing that is limited, with a wait in the
    refusal so a guest knows what to do."""
    pid = register(hub, event["id"], stem="DSC_9", sha="limits", shared=True)
    store(hub, copyparty, tmp_path, event, pid)
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]
    token = anon.get(f"/api/share/{address}/gallery").json()["photos"][0]["token"]
    url = f"/api/share/{address}/photos/{token}"

    for _ in range(300):  # scrolling a gallery, and reloading it, on one wifi
        assert anon.get(f"{url}/thumb").status_code == 200
        assert anon.get(f"{url}/view").status_code == 200

    # Downloads are the work, so they are the ones counted — and the guest surface enforces it too,
    # since that is the app a tunnel forwards. A guest saving a whole event by hand passes easily.
    guest = TestClient(create_guest_app(hub.app))
    for _ in range(120):
        assert guest.get(f"/api/share/{address}/photos/{token}/download").status_code == 200

    refused = guest.get(f"/api/share/{address}/photos/{token}/download")
    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) >= 1
    assert "try again in about" in refused.json()["detail"]
