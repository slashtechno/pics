"""Owner login: a password, or Tinyauth through OIDC. The browser gets a signed cookie; the importer
sends a bearer token.

`require_owner` guards the owner router. The guest app (`create_guest_app` in hub/app.py) never
mounts that router, so what the internet can reach is decided by which app a port serves, not here.
"""

import hmac

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel

from pics.config import HubSettings
from pics.hub.deps import get_security_log, get_settings
from pics.hub.security.guards import same_origin
from pics.hub.security.log import SecurityLog

COOKIE = "pics_session"
SESSION_DAYS = 30
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

public_router = APIRouter(prefix="/auth", tags=["auth"])


def _signer(settings: HubSettings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="owner-session")


def _bearer_ok(request: Request, settings: HubSettings) -> bool:
    bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
    return bool(bearer) and hmac.compare_digest(bearer, settings.password)


def _session_value(settings: HubSettings, method: str) -> str:
    """What a session cookie says: how it was earned, and a fingerprint of the password it was earned under.
    Changing the password, or turning OIDC off, therefore ends the sessions it vouched for."""
    fingerprint = hmac.new(settings.secret_key.encode(), settings.password.encode(), "sha256").hexdigest()[:16]
    return f"{method}:{fingerprint}"


def _cookie_ok(request: Request, settings: HubSettings) -> bool:
    try:
        value = _signer(settings).loads(request.cookies.get(COOKIE, ""), max_age=SESSION_DAYS * 86400)
    except BadSignature:
        return False
    if value == _session_value(settings, "password"):
        return True
    return settings.oidc_enabled and value == _session_value(settings, "oidc")


def _set_session(response: Response, settings: HubSettings, method: str) -> None:
    """The one place the owner cookie is written, by both logins."""
    response.set_cookie(
        COOKIE,
        _signer(settings).dumps(_session_value(settings, method)),
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        samesite="strict",
        # No Secure flag: the owner logs in over plain http on the LAN or tailnet, and a Secure cookie
        # set there is never sent back over http — login would look fine and then bounce to the form.
        # https, where used, comes from the tunnel; it works fine without the flag.
    )


def _record_login(request: Request, security: SecurityLog) -> None:
    ip = request.state.client_ip
    with request.app.state.sessions() as db:
        new_ip = not security.seen_ip(db, "login_ok", ip)
    security.record("login_ok", ip, request.headers.get("user-agent", ""))
    if new_ip:
        security.record("login_new_ip", ip, request.headers.get("user-agent", ""))


def make_oauth(settings: HubSettings) -> OAuth:
    """The OIDC client for Tinyauth. Discovery happens when the browser starts the login round trip."""
    oauth = OAuth()
    oauth.register(
        name="tinyauth",
        server_metadata_url=settings.oidc_issuer.rstrip("/") + "/.well-known/openid-configuration",
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_client_secret,
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth


def require_owner(request: Request, settings: HubSettings = Depends(get_settings)) -> None:
    if _bearer_ok(request, settings):
        return
    if not _cookie_ok(request, settings):
        raise HTTPException(401, "Log in first")
    if request.method not in SAFE_METHODS and not same_origin(request):
        raise HTTPException(403, "Cross-site request refused")


class LoginIn(BaseModel):
    password: str


class Me(BaseModel):
    """Who "you" are on this surface. `public_surface` is the guest app's tell: it has no login, so
    the SPA sends /login and /import home instead of showing forms that can never work. `oidc` is
    whether this app offers the Tinyauth button."""

    owner: bool
    public_surface: bool = False
    oidc: bool = False


@public_router.post("/login")  # limited by hub/ratelimit.py, like every other limited route
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    settings: HubSettings = Depends(get_settings),
    security: SecurityLog = Depends(get_security_log),
) -> Me:
    if not hmac.compare_digest(body.password, settings.password):
        security.record("login_failed", request.state.client_ip)
        raise HTTPException(401, "Wrong password")
    _record_login(request, security)
    _set_session(response, settings, "password")
    return Me(owner=True)


def _redirect_url(request: Request, settings: HubSettings) -> str:
    """The callback Tinyauth sends the browser back to: the configured address, else the one this request came to.
    Tinyauth refuses any address it was not given, so a forged Host or X-Forwarded-Proto only breaks the forger's own login."""
    if settings.oidc_redirect_url:
        return settings.oidc_redirect_url
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{scheme}://{request.headers['host']}/api/auth/oidc/callback"


@public_router.get("/oidc/login")
async def oidc_login(request: Request, settings: HubSettings = Depends(get_settings)):
    if not settings.oidc_enabled:
        raise HTTPException(404)
    return await request.app.state.oauth.tinyauth.authorize_redirect(request, _redirect_url(request, settings))


@public_router.get("/oidc/callback")
async def oidc_callback(
    request: Request,
    settings: HubSettings = Depends(get_settings),
    security: SecurityLog = Depends(get_security_log),
):
    if not settings.oidc_enabled:
        raise HTTPException(404)
    try:
        token = await request.app.state.oauth.tinyauth.authorize_access_token(request)
    except OAuthError as e:  # a wrong or expired state, or the provider refusing: not a server fault
        raise HTTPException(400, "Sign-in failed, start again") from e
    info = token.get("userinfo") or {}
    # Only the Tinyauth user name counts: an email in HUB_OIDC_USERS is not a way in.
    if info.get("preferred_username") not in settings.oidc_user_list:
        security.record("login_failed", request.state.client_ip)
        raise HTTPException(403, "Not the owner")
    _record_login(request, security)
    response = RedirectResponse("/", status_code=303)
    _set_session(response, settings, "oidc")
    return response


@public_router.post("/logout")
def logout(response: Response) -> Me:
    response.delete_cookie(COOKIE)
    return Me(owner=False)


@public_router.get("/me")
def me(request: Request, settings: HubSettings = Depends(get_settings)) -> Me:
    owner = _bearer_ok(request, settings) or _cookie_ok(request, settings)
    return Me(owner=owner, oidc=settings.oidc_enabled)
