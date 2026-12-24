"""Shared fixtures. Storage tests run against a real copyparty, never a mock: its refusal to
delete or overwrite is the safety property the whole app relies on."""

import io
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

# Before pics is imported: never let a developer's real settings file leak into a test
os.environ["PICS_CONFIG_FILE"] = str(Path(tempfile.mkdtemp()) / "config.toml")

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from pics.config import CopypartySettings, HubSettings, ImporterSettings, ProfileLink, models_dir
from pics.hub.app import create_app, create_guest_app
from pics.storage import Storage, open_storage

# Settings exported in the developer's shell must not reach a test either
for name in [n for n in os.environ if n.startswith(("COPYPARTY_", "HUB_", "IMPORTER_"))]:
    del os.environ[name]

EXAMPLE_CONF = Path(__file__).resolve().parents[2] / "copyparty.example.conf"
ADMIN_PW, APP_PW, OWNER_PW = "admin-pw", "app-pw", "owner-password-for-tests"

# Tests that read EXIF or recognise faces need these on the machine; without them they skip, not fail.
# insightface looks for its model at <root>/models/buffalo_l.
FACE_MODELS = models_dir()
needs_exiftool = pytest.mark.skipif(shutil.which("exiftool") is None, reason="exiftool is not installed")
needs_face_models = pytest.mark.skipif(
    not (FACE_MODELS / "models" / "buffalo_l").is_dir(),
    reason=f"face models missing: {FACE_MODELS}/models/buffalo_l (run `pics hub` once to download it)",
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(url: str, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            httpx.get(url, timeout=1)
            return
        except httpx.TransportError:
            time.sleep(0.2)
    raise TimeoutError(url)


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Limiters live for the whole process; every test client looks like the same IP."""
    from pics.hub.ratelimit import reset_limits

    reset_limits()


@pytest.fixture(scope="session")
def copyparty_server(tmp_path_factory):
    """copyparty.example.conf, so the accounts and permissions a reader copies are the ones every test relies on. Only
    the places and secrets differ, plus indexing (e2dsa) and WebDAV overwriting (daw), which must not weaken the refusals."""
    root = tmp_path_factory.mktemp("copyparty")
    port = free_port()
    text = EXAMPLE_CONF.read_text()
    for example, ours in {
        "p: 3923": f"p: {port}\n  daw\n  e2dsa",
        "admin: change-me-admin": f"admin: {ADMIN_PW}",
        "pics: change-me-pics": f"pics: {APP_PW}",
        "  data/photos\n": f"  {root / 'photos'}\n",
        "  data/photos-trash\n": f"  {root / 'photos-trash'}\n",
    }.items():
        assert text.count(example) == 1, f"{EXAMPLE_CONF.name} no longer has {example!r} once"
        text = text.replace(example, ours)
    conf = root / "cp.conf"
    conf.write_text(text)
    proc = subprocess.Popen(
        [sys.executable, "-m", "copyparty", "-c", str(conf), "-q"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    wait_for(url)
    yield {"url": url, "disk": root / "photos"}
    proc.terminate()
    proc.wait()


@pytest.fixture
def cp_settings(copyparty_server, request) -> CopypartySettings:
    # Each test gets its own folder inside /photos so tests can't see each other's files.
    name = request.node.name.replace("[", "_").replace("]", "")
    return CopypartySettings(
        url=copyparty_server["url"], password=APP_PW, root=f"/photos/{name}", trash_root=f"/photos-trash/{name}"
    )


@pytest.fixture
def storage(cp_settings) -> Storage:
    return open_storage(cp_settings)


@pytest.fixture
def hub_settings(tmp_path) -> HubSettings:
    return HubSettings(
        password=OWNER_PW,
        secret_key="test-secret-key-that-is-long-enough-to-pass",
        data_dir=tmp_path / "hub",
        links=[ProfileLink(text="example.com", url="https://example.com"), ProfileLink(text="@tester", url="https://instagram.com/tester")],
        artist="Tester",
    )


@pytest.fixture
def hub(hub_settings, cp_settings) -> TestClient:
    """Hub API as the owner (bearer token, like the importer)."""
    app = create_app(hub_settings, cp_settings, start_background=False)
    return TestClient(app, headers={"Authorization": f"Bearer {OWNER_PW}"})


@pytest.fixture
def anon(hub) -> TestClient:
    """The same hub, as a stranger with no credentials."""
    return TestClient(hub.app)


@pytest.fixture
def guest(hub) -> TestClient:
    """The public surface a tunnel forwards: the same hub, with only the guest routes mounted."""
    return TestClient(create_guest_app(hub.app))


@pytest.fixture
def live_hub(hub_settings, cp_settings):
    """The hub on a real port, for the importer, which talks HTTP."""
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(hub_settings, cp_settings, start_background=False),
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    wait_for(url + "/api/auth/me")
    yield url
    server.should_exit = True
    thread.join()


def make_photo(
    path: Path,
    *,
    color=(120, 120, 120),
    when: datetime | None = None,
    subsec: str = "00",
    rating: int = 0,
    serial: str = "1001",
    text: str | None = None,
    base: Image.Image | None = None,
    size=(1600, 1067),
) -> Path:
    """A JPEG with the EXIF a camera would write. `base` lets a test use a real image (faces)."""
    img = base.copy() if base else Image.new("RGB", size, color)
    if text:
        from PIL import ImageFont

        font = ImageFont.load_default(size=int(img.height * 0.3))
        ImageDraw.Draw(img).text((img.width * 0.35, img.height * 0.3), text, font=font, fill=(255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "JPEG", quality=90)
    args = [
        "exiftool",
        "-q",
        "-overwrite_original",
        "-Model=TEST CAM",
        f"-SerialNumber={serial}",
        f"-Rating={rating}",
        f"-SubSecTimeOriginal={subsec}",
    ]
    if when:
        args.append(f"-DateTimeOriginal={when:%Y:%m:%d %H:%M:%S}")
    subprocess.run([*args, str(path)], check=True)
    return path


def make_raw_for(jpeg: Path) -> Path:
    """Stand-in RAW next to a JPEG: different bytes, same name, with an embedded JPEG (as a real NEF has) that
    exiftool can extract. exiftool won't write a file named .NEF that isn't one, so write first, rename after."""
    tmp = jpeg.with_name(jpeg.stem + "-raw.jpg")
    tmp.write_bytes(jpeg.read_bytes())
    embedded = jpeg.with_name(jpeg.stem + "-embedded.jpg")
    Image.open(jpeg).resize((480, 320)).save(embedded, quality=80)
    subprocess.run(["exiftool", "-q", "-overwrite_original", f"-ThumbnailImage<={embedded}", str(tmp)], check=True)
    embedded.unlink()
    return tmp.rename(jpeg.with_suffix(".NEF"))


@pytest.fixture
def event(hub) -> dict:
    return hub.post("/api/events", json={"name": "Championship / game", "date": "2026-10-03"}).json()


def textured_jpeg(width=2048, height=1365, quality=90) -> bytes:
    """A photo-like test image at download size: full 0-255 contrast at many scales, like real luma.
    Generated, so tests don't depend on gitignored photos."""
    import cv2
    import numpy as np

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


CARD_START = datetime(2026, 10, 3, 18, 0, 0)


# insightface's own sample: a group photo, so no real photos ship with the tests
@pytest.fixture
def group_photo() -> Image.Image:
    from insightface.data import get_image

    return Image.fromarray(get_image("t1")[:, :, ::-1])


@pytest.fixture
def card(tmp_path, group_photo) -> Path:
    dcim = tmp_path / "card" / "DCIM"
    a, b = dcim / "100NIKON", dcim / "101NIKON"
    make_raw_for(make_photo(a / "DSC_0001.JPG", base=group_photo, when=CARD_START, rating=3))
    make_photo(a / "DSC_0002.JPG", when=CARD_START + timedelta(seconds=10), text="23", color=(150, 40, 40))
    make_photo(a / "DSC_0003.JPG", when=CARD_START + timedelta(seconds=10), subsec="20", text="23", color=(150, 40, 40))
    make_photo(a / "DSC_0004.JPG", when=CARD_START + timedelta(seconds=30), color=(4, 4, 4))
    make_photo(a / "DSC_0005.JPG", when=CARD_START + timedelta(seconds=60), color=(90, 140, 90))
    # The counter wrapped onto a new folder: same name, different photo
    make_photo(b / "DSC_0005.JPG", when=CARD_START + timedelta(seconds=90), color=(90, 90, 160))
    return dcim


@pytest.fixture
def importer_settings(live_hub) -> ImporterSettings:
    return ImporterSettings(hub_url=live_hub, hub_password=OWNER_PW)


@pytest.fixture
def owner(live_hub) -> httpx.Client:
    """The hub on a real port, as the owner."""
    return httpx.Client(base_url=live_hub, headers={"Authorization": f"Bearer {OWNER_PW}"})
