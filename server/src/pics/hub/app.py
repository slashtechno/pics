"""The hub: one process, two apps.

The full app (`create_app`) is the owner's: cull UI, apply step, settings, everything — password-gated.
The guest surface (`create_guest_app`) is a second app over the same state that mounts only the share
routes and the portfolio, and serves no auth or owner route at all. It listens on its own port, so
what a tunnel forwards is all a stranger can ever reach — the boundary is structural, not a path list
in a proxy config. See docs/security.md.
"""

import logging
import threading

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from PIL import Image
from sqlalchemy.orm import sessionmaker
from starlette.middleware.sessions import SessionMiddleware

from pics.analysis import faces
from pics.config import APP_NAME, CopypartySettings, HubSettings, models_dir
from pics.hub import auth
from pics.hub.backup import start_backups
from pics.hub.db import make_engine, migrate
from pics.hub.events.routes import router as events_router
from pics.hub.export.routes import router as export_router
from pics.hub.health import router as health_router
from pics.hub.ingest.routes import router as ingest_router
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.photos.routes import router as photos_router
from pics.hub.previews import Previews
from pics.hub.ratelimit import RateLimits
from pics.hub.security.canary import ensure_canary
from pics.hub.security.guards import SecurityHeaders
from pics.hub.security.log import SecurityLog
from pics.hub.security.routes import router as security_router
from pics.hub.settings.routes import router as settings_router
from pics.hub.share.hidden import MarkError
from pics.hub.share.portfolio import discoverable_router, profile_router
from pics.hub.share.routes import router as share_router
from pics.hub.stats import geo
from pics.hub.stats.log import Stats
from pics.hub.stats.routes import router as stats_router
from pics.hub.trash.galleries import router as galleries_router
from pics.hub.trash.ops import FileOps
from pics.hub.trash.purge import start_purger
from pics.hub.trash.routes import router as trash_router
from pics.storage import StorageError, open_storage
from pics.web import mount_spa

# Every API path a stranger may reach, on either surface. Declared once, here, next to the split it
# describes: `test_every_non_public_route_requires_login` fails on any owner route outside this list,
# and `test_every_route_on_the_guest_surface_is_a_public_one` fails if the guest app grows one.
PUBLIC_API_PREFIXES = ("/api/auth/", "/api/share/", "/api/discoverable", "/api/profile")


log = logging.getLogger(__name__)


def _bare_app(title: str, behind_tunnel: bool = False) -> FastAPI:
    # No /docs or /openapi.json: no reason to hand the internet a map of the API. `pics gen` still
    # writes the schema the web app is typed from.
    app = FastAPI(title=title, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RateLimits, behind_tunnel=behind_tunnel)  # before SecurityHeaders, so its headers reach a 429 too
    app.add_middleware(SecurityHeaders)
    return app


def create_app(
    settings: HubSettings, copyparty_settings: CopypartySettings, *, start_background: bool = True
) -> FastAPI:
    migrate(settings.data_dir)
    engine = make_engine(settings.data_dir)

    app = _bare_app(f"{APP_NAME} hub")

    @app.exception_handler(StorageError)
    def storage_failed(_: Request, e: StorageError):
        # Owner surface only: the message names folders on the NAS, which a guest must never read.
        log.warning("storage: %s", e)
        return JSONResponse({"detail": f"The NAS storage failed: {e}"}, status_code=502)

    @app.exception_handler(MarkError)
    def mark_unsayable(_: Request, e: MarkError):
        return JSONResponse({"detail": str(e)}, status_code=422)

    sessions = sessionmaker(engine, expire_on_commit=False)
    app.state.settings = settings
    app.state.sessions = sessions
    # OIDC is an optional second way in, on the owner app only. Its round-trip state lives in a
    # SameSite=Lax cookie without Secure, like the owner cookie, so it works over plain http on the
    # LAN and over https. The guest app never gets this middleware or the oauth client.
    app.state.oauth = None
    if settings.oidc_enabled:
        app.add_middleware(
            SessionMiddleware,
            secret_key=settings.secret_key,
            session_cookie="pics_oidc",
            same_site="lax",
            https_only=False,
        )
        app.state.oauth = auth.make_oauth(settings)
    app.state.storage = open_storage(copyparty_settings)
    app.state.previews = Previews(settings.data_dir)
    app.state.sweeper = PreviewSweeper(sessions, app.state.storage, app.state.previews, background=start_background)
    app.state.file_ops = FileOps(sessions, background=start_background)
    app.state.security = SecurityLog(sessions, settings.alert_urls.split())
    app.state.stats = Stats(sessions)
    with sessions() as db:
        ensure_canary(db)
    if start_background:
        start_purger(
            sessions,
            app.state.storage,
            app.state.previews,
            settings,
            app.state.file_ops,
            housekeeping=lambda: (app.state.security.prune(), app.state.stats.prune()),
        )
        app.state.sweeper.sweep()  # startup: also what heals a crash between a file move and its rebuild
        start_backups(sessions, settings.data_dir, settings)

    # Two routers so auth can't be forgotten: anything on `owner` requires login.
    public = APIRouter(prefix="/api")
    public.include_router(auth.public_router)
    public.include_router(share_router)
    public.include_router(discoverable_router)
    owner = APIRouter(prefix="/api", dependencies=[Depends(auth.require_owner)])
    for router in (
        events_router,
        galleries_router,
        photos_router,
        export_router,
        ingest_router,
        trash_router,
        security_router,
        stats_router,
        settings_router,
        profile_router,
        health_router,
    ):
        owner.include_router(router)
    app.include_router(public)
    app.include_router(owner)
    mount_spa(app)

    if start_background:
        # Load (and on first run download) the face model now, not during a stranger's first search.
        blank = Image.new("RGB", (64, 64))
        threading.Thread(target=faces.detect, args=(blank, models_dir(settings.data_dir)), daemon=True).start()
        threading.Thread(target=geo.preload, daemon=True).start()
    return app


def create_guest_app(owner_app: FastAPI) -> FastAPI:
    """The guest surface: share pages and the portfolio only, over the owner app's state (sessions,
    storage, previews, security log). Mount no owner or auth route here, ever: everything on this
    port must be safe for the whole internet, because a tunnel forwards it in full."""
    guest = _bare_app(f"{APP_NAME} hub (guests)", behind_tunnel=True)
    guest.state = owner_app.state

    @guest.exception_handler(StorageError)
    def storage_failed(_: Request, e: StorageError):
        log.warning("storage: %s", e)
        return JSONResponse(
            {"detail": "The photos can't be reached right now. Try again in a few minutes."}, status_code=503
        )

    @guest.exception_handler(MarkError)
    def mark_unsayable(_: Request, e: MarkError):
        log.warning("a guest download failed: %s", e)
        return JSONResponse({"detail": "This photo can't be downloaded right now."}, status_code=503)

    @guest.get("/api/auth/me", tags=["auth"])
    def guest_me() -> auth.Me:
        return auth.Me(owner=False, public_surface=True)

    api = APIRouter(prefix="/api")
    api.include_router(share_router)
    api.include_router(discoverable_router)
    api.include_router(profile_router)
    guest.include_router(api)

    # Anything else under /api: 404 for every method (registered after the real routes, so it only
    # catches the leftovers). A stray caller — an old login form, say — gets "not found" rather than
    # a puzzling "method not allowed".
    def not_found(path: str):
        raise HTTPException(404)

    guest.add_api_route(
        "/api/{path:path}",
        not_found,
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    mount_spa(guest, public=True)
    return guest
