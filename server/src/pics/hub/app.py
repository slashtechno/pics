"""The hub: one process, two apps.

The full app (`create_app`) is the owner's: cull UI, apply step, settings, everything — password-gated.
The guest surface (`create_guest_app`) is a second app over the same state that mounts only the share
routes and the portfolio, and serves no auth or owner route at all. It listens on its own port, so
what a tunnel forwards is all a stranger can ever reach — the boundary is structural, not a path list
in a proxy config. See docs/security.md.
"""

import threading

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from PIL import Image
from sqlalchemy.orm import sessionmaker

from pics.analysis import faces
from pics.config import APP_NAME, CopypartySettings, HubSettings
from pics.copyparty import Copyparty
from pics.hub import auth
from pics.hub.backup import start_backups
from pics.hub.db import make_engine, migrate
from pics.hub.deps import Previews
from pics.hub.events.routes import router as events_router
from pics.hub.export.routes import router as export_router
from pics.hub.ingest.routes import router as ingest_router
from pics.hub.photos.routes import router as photos_router
from pics.hub.ratelimit import RateLimits
from pics.hub.security.canary import ensure_canary
from pics.hub.security.guards import SecurityHeaders
from pics.hub.security.log import SecurityLog
from pics.hub.security.routes import router as security_router
from pics.hub.settings_runtime import router as settings_router
from pics.hub.share.routes import discoverable_router, profile_router
from pics.hub.share.routes import router as share_router
from pics.hub.trash.purge import start_purger
from pics.hub.trash.routes import router as trash_router
from pics.web import mount_spa

# Every API path a stranger may reach, on either surface. Declared once, here, next to the split it
# describes: `test_every_non_public_route_requires_login` fails on any owner route outside this list,
# and `test_every_route_on_the_guest_surface_is_a_public_one` fails if the guest app grows one.
PUBLIC_API_PREFIXES = ("/api/auth/", "/api/share/", "/api/discoverable", "/api/profile")


def create_app(
    settings: HubSettings, copyparty_settings: CopypartySettings, *, start_background: bool = True
) -> FastAPI:
    migrate(settings.data_dir)
    engine = make_engine(settings.data_dir)

    # No /docs or /openapi.json: no reason to hand the internet a map of the API. `pics gen` still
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
    app.add_middleware(RateLimits)  # before SecurityHeaders, so its headers reach a 429 too
    app.add_middleware(SecurityHeaders)
    if start_background:
        start_purger(sessions, app.state.copyparty, app.state.previews, settings)
        start_backups(sessions, settings.data_dir, settings)

    # Two routers so auth can't be forgotten: anything on `owner` requires login.
    public = APIRouter(prefix="/api")
    public.include_router(auth.public_router)
    public.include_router(share_router)
    public.include_router(discoverable_router)
    owner = APIRouter(prefix="/api", dependencies=[Depends(auth.require_owner)])
    for router in (
        events_router,
        photos_router,
        export_router,
        ingest_router,
        trash_router,
        security_router,
        settings_router,
        profile_router,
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


def create_guest_app(owner_app: FastAPI) -> FastAPI:
    """The guest surface: share pages and the portfolio only, over the owner app's state (sessions,
    copyparty, previews, security log). Mount no owner or auth route here, ever: everything on this
    port must be safe for the whole internet, because a tunnel forwards it in full."""
    guest = FastAPI(title=f"{APP_NAME} hub (guests)", docs_url=None, redoc_url=None, openapi_url=None)
    guest.state = owner_app.state
    guest.add_middleware(RateLimits)
    guest.add_middleware(SecurityHeaders)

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
    guest.add_api_route(
        "/api/{path:path}",
        lambda path: (_ for _ in ()).throw(HTTPException(404)),
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    mount_spa(guest, public=True)
    return guest
