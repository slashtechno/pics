"""The import page's API. Runs on the machine with the photos and binds to localhost only."""

import logging
import os
import sys
import threading
from datetime import date
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from pics.analysis.files import JPEG_EXTS, RAW_EXTS, find_pairs
from pics.config import APP_NAME, CopypartySettings, ImporterSettings
from pics.importer.hub_client import HubClient, HubError
from pics.importer.pipeline import Phase, Status, run_import, safe_dir
from pics.storage import StorageError, open_storage
from pics.web import mount_spa


class Source(BaseModel):
    path: str
    label: str


class BrowseOut(BaseModel):
    path: str
    parent: str | None
    dirs: list[Source]  # directories only, hidden ones skipped


class ScanIn(BaseModel):
    path: str


class ScanOut(BaseModel):
    path: str
    jpegs: int
    raws: int
    bytes: int


class NewEvent(BaseModel):
    name: str
    date: date


class StartIn(BaseModel):
    path: str
    event_id: int
    subfolder: str = ""  # where inside the event's NAS folder these files go; "" = straight in
    mirror: bool = False  # also keep the source folder's own folder names, inside that sub-folder
    reimport: bool = False  # also import files you deleted from the trash before; without it they are skipped


class Info(BaseModel):
    hub_url: str


class HubEvent(BaseModel):
    id: int
    name: str
    date: date
    folder: str  # what tells an event from a later one that was given the same id
    photo_count: int


def memory_cards() -> list[Source]:
    """Mounted volumes with a DCIM folder: what a camera card looks like on every OS."""
    if sys.platform == "darwin":
        roots = list(Path("/Volumes").glob("*"))
    elif sys.platform == "win32":
        roots = [Path(f"{c}:/") for c in "DEFGHIJKLMNOPQRSTUVWXYZ"]  # not A-C: floppies and the system drive
    else:
        roots = list(Path("/media").glob("*/*")) + list(Path("/run/media").glob("*/*"))
    return [Source(path=str(r / "DCIM"), label=r.name or str(r)) for r in roots if (r / "DCIM").is_dir()]


def _open_folder(path: str) -> Path:
    """The folder, or an answer saying why not. Opening it here matters: a folder search skips what it may not read,
    so a locked card would look empty."""
    folder = Path(path).expanduser()
    if not folder.is_dir():
        raise HTTPException(404, f"No folder at {folder}")
    with os.scandir(folder):
        return folder


def create_app(settings: ImporterSettings, copyparty_settings: CopypartySettings, models_dir: Path) -> FastAPI:
    hub = HubClient(settings.hub_url, settings.hub_password)
    storage = open_storage(copyparty_settings, settings.nas_mount)
    status = Status()
    starting = threading.Lock()  # start() is a sync route, so two POSTs can run at once on the threadpool
    api = APIRouter(prefix="/api/import", tags=["import"])

    @api.get("/info")
    def info() -> Info:
        return Info(hub_url=settings.hub_url)

    @api.get("/sources")
    def sources() -> list[Source]:
        return memory_cards()

    @api.get("/browse")
    def browse(path: str = "") -> BrowseOut:
        """Directories of one folder, for the picker. Empty: the home folder."""
        folder = _open_folder(path or "~")
        dirs = sorted(
            (d for d in folder.iterdir() if d.is_dir() and not d.name.startswith(".")),
            key=lambda d: d.name.lower(),
        )
        return BrowseOut(
            path=str(folder),
            parent=str(folder.parent) if folder != folder.parent else None,
            dirs=[Source(path=str(d), label=d.name) for d in dirs],
        )

    @api.post("/scan")
    def scan(body: ScanIn) -> ScanOut:
        folder = _open_folder(body.path)
        files = [p for pair in find_pairs(folder) for _, p in pair.files]
        return ScanOut(
            path=str(folder),
            jpegs=sum(p.suffix.lower() in JPEG_EXTS for p in files),
            raws=sum(p.suffix.lower() in RAW_EXTS for p in files),
            bytes=sum(p.stat().st_size for p in files),
        )

    @api.get("/events")
    def events() -> list[HubEvent]:
        return [HubEvent.model_validate(e) for e in hub.events()]

    @api.post("/events")
    def create_event(body: NewEvent) -> HubEvent:
        return HubEvent.model_validate(hub.create_event(body.name, body.date.isoformat()))

    @api.post("/start", status_code=202)
    def start(body: StartIn) -> Status:
        nonlocal status, hub, storage
        folder = _open_folder(body.path)  # the card may have been taken out since the scan
        try:
            subfolder = safe_dir(body.subfolder)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        with starting:  # the check and the new Status are one step, or two POSTs would both start an import
            if status.running:
                raise HTTPException(409, "An import is already running")
            # Strict, and rebuilt per import: if the hub or NAS is down, say so once now, not once per file;
            # and one that came up since the page opened is picked up.
            hub = HubClient(settings.hub_url, settings.hub_password, strict=True)
            storage = open_storage(copyparty_settings, settings.nas_mount, strict=True)
            status = Status(phase=Phase.scanning)  # set here, not in the thread, so a second POST sees it and gets the 409
            threading.Thread(
                target=run_import,
                args=(folder, body.event_id, hub, storage, models_dir, status),
                kwargs={"subfolder": subfolder, "mirror": body.mirror, "reimport": body.reimport},
                daemon=True,
            ).start()
            return status

    @api.post("/stop", status_code=202)
    def stop() -> Status:
        """Ask the running import to stop as soon as it can: analysis stops before the next photo,
        uploads still queued are skipped and stay pending (they resume on the next run, or can be
        dropped on the hub). A GET /status afterwards shows phase=stopped. An import that has already
        ended is left as it is: asking it to stop is not an error, the click just came too late."""
        if status.running:
            status.aborted = True
        return status

    @api.get("/status")
    def get_status() -> Status:
        return status

    app = FastAPI(title=f"{APP_NAME} importer")
    # There is no login, and binding to localhost alone doesn't keep websites out: one can point its own name at
    # 127.0.0.1 (DNS rebinding) and read these answers. Its requests still carry that name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    log = logging.getLogger("uvicorn.error")  # so the reason also shows in the terminal, not just on the page

    def refused(_, e):
        log.warning("%s", e)
        return JSONResponse({"detail": str(e)}, status_code=502)

    app.add_exception_handler(HubError, refused)
    app.add_exception_handler(StorageError, refused)

    @app.exception_handler(PermissionError)
    def unreadable(_, e: PermissionError):
        return JSONResponse({"detail": f"This computer won't let pics read {e.filename}"}, status_code=403)

    app.include_router(api)
    mount_spa(app)
    return app
