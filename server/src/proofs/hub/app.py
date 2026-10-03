"""The hub: database, cull UI, apply step, and the public share pages."""

import threading

from fastapi import APIRouter, Depends, FastAPI
from PIL import Image
from sqlalchemy.orm import sessionmaker

from proofs.analysis import faces
from proofs.config import APP_NAME, CopypartySettings, HubSettings
from proofs.copyparty import Copyparty
from proofs.hub import auth
from proofs.hub.backup import start_backups
from proofs.hub.db import make_engine, migrate
from proofs.hub.deps import Previews
from proofs.hub.events.routes import router as events_router
from proofs.hub.export.routes import router as export_router
from proofs.hub.ingest.routes import router as ingest_router
from proofs.hub.photos.routes import router as photos_router
from proofs.hub.security.canary import ensure_canary
from proofs.hub.security.guards import SecurityHeaders
from proofs.hub.security.log import SecurityLog
from proofs.hub.security.routes import router as security_router
from proofs.hub.share.routes import router as share_router
from proofs.hub.share.watermark import owner_router as watermark_router
from proofs.hub.trash.purge import start_purger
from proofs.hub.trash.routes import router as trash_router
from proofs.web import mount_spa


def create_app(
    settings: HubSettings, copyparty_settings: CopypartySettings, *, start_background: bool = True
) -> FastAPI:
    migrate(settings.data_dir)
    engine = make_engine(settings.data_dir)

    # No /docs or /openapi.json: no reason to hand the internet a map of the API. `proofs gen` still
    # writes the schema the web app is typed from.
    app = FastAPI(title=f"{APP_NAME} hub", docs_url=None, redoc_url=None, openapi_url=None)
    sessions = sessionmaker(engine, expire_on_commit=False)
    app.state.settings = settings
    app.state.sessions = sessions
    app.state.copyparty = Copyparty(copyparty_settings)
    app.state.previews = Previews(settings.data_dir)
    app.state.security = SecurityLog(sessions, settings.alert_urls.split())
    app.state.security.prune()
    with sessions() as db:
        ensure_canary(db, copyparty_settings.root)
    app.add_middleware(SecurityHeaders)
    if start_background:
        start_purger(sessions, app.state.copyparty, app.state.previews, settings.trash_days)
        start_backups(settings.data_dir, settings.backups_keep)

    # Two routers so auth can't be forgotten: anything on `owner` requires login.
    public = APIRouter(prefix="/api")
    public.include_router(auth.public_router)
    public.include_router(share_router)
    owner = APIRouter(prefix="/api", dependencies=[Depends(auth.require_owner)])
    for router in (
        events_router,
        photos_router,
        export_router,
        ingest_router,
        trash_router,
        security_router,
        watermark_router,
    ):
        owner.include_router(router)
    app.include_router(public)
    app.include_router(owner)
    mount_spa(app)

    if start_background:
        # Load (and on first run download) the face model now, not during a stranger's first search.
        blank = Image.new("RGB", (64, 64))
        threading.Thread(target=faces.detect, args=(blank, settings.data_dir / "models"), daemon=True).start()
    return app
