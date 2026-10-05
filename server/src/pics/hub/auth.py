"""Owner login. One password; the browser gets a signed cookie, the importer sends a bearer token.

What the internet can reach is decided by the proxy config (deploy.md), not here: the owner pages
are protected by the password, its rate limit, and the same-origin check below - not by guessing
which request came through a proxy.
"""

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel

from pics.config import HubSettings
from pics.hub.deps import get_security_log, get_settings
from pics.hub.ratelimit import RateLimit, client_ip
from pics.hub.security.guards import same_origin
from pics.hub.security.log import SecurityLog

COOKIE = "pics_session"
SESSION_DAYS = 30
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

public_router = APIRouter(prefix="/auth", tags=["auth"])
login_limit = RateLimit(5, 5, "login attempts")


def _signer(settings: HubSettings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="owner-session")


def _bearer_ok(request: Request, settings: HubSettings) -> bool:
    bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
    return bool(bearer) and hmac.compare_digest(bearer, settings.password)


def _cookie_ok(request: Request, settings: HubSettings) -> bool:
    try:
        _signer(settings).loads(request.cookies.get(COOKIE, ""), max_age=SESSION_DAYS * 86400)
        return True
    except BadSignature:
        return False


def require_owner(
    request: Request, settings: HubSettings = Depends(get_settings), security: SecurityLog = Depends(get_security_log)
) -> None:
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
    the SPA sends /login and /import home instead of showing forms that can never work."""
    owner: bool
    public_surface: bool = False


@public_router.post("/login", dependencies=[Depends(login_limit)])
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    settings: HubSettings = Depends(get_settings),
    security: SecurityLog = Depends(get_security_log),
) -> Me:
    ip = client_ip(request)
    if not hmac.compare_digest(body.password, settings.password):
        security.record("login_failed", ip)
        raise HTTPException(401, "Wrong password")
    with request.app.state.sessions() as db:
        new_ip = not security.seen_ip(db, "login_ok", ip)
    security.record("login_ok", ip, request.headers.get("user-agent", ""))
    if new_ip:
        security.record("login_new_ip", ip, request.headers.get("user-agent", ""))
    response.set_cookie(
        COOKIE,
        _signer(settings).dumps("owner"),
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        samesite="strict",
        # No Secure flag: the owner logs in over plain http on the LAN or tailnet, and a Secure cookie
        # set there is never sent back over http — login would look fine and then bounce to the form.
        # https, where used, comes from the tunnel; it works fine without the flag.
    )
    return Me(owner=True)


@public_router.post("/logout")
def logout(response: Response) -> Me:
    response.delete_cookie(COOKIE)
    return Me(owner=False)


@public_router.get("/me")
def me(request: Request, settings: HubSettings = Depends(get_settings)) -> Me:
    owner = _bearer_ok(request, settings) or _cookie_ok(request, settings)
    return Me(owner=owner)
