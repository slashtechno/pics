"""Owner login. One password; the browser gets a signed cookie, the importer sends a bearer token.

Owner routes refuse requests that came through a proxy or tunnel unless HUB_OWNER_OVER_INTERNET is
on, so from the internet the owner pages don't exist. See docs/security.md.
"""

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel

from proofs.config import HubSettings
from proofs.hub.deps import get_security_log, get_settings
from proofs.hub.ratelimit import RateLimit, client_ip
from proofs.hub.security.guards import came_through_proxy, same_origin
from proofs.hub.security.log import SecurityLog

COOKIE = "proofs_session"
SESSION_DAYS = 30
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

public_router = APIRouter(prefix="/auth", tags=["auth"])
login_limit = RateLimit(5, 60)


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


def _reachable(request: Request, settings: HubSettings) -> bool:
    return settings.owner_over_internet or not came_through_proxy(request)


def require_owner(
    request: Request, settings: HubSettings = Depends(get_settings), security: SecurityLog = Depends(get_security_log)
) -> None:
    if not _reachable(request, settings):
        security.record("owner_blocked", client_ip(request), f"{request.method} {request.url.path}")
        raise HTTPException(404)
    if _bearer_ok(request, settings):
        return
    if not _cookie_ok(request, settings):
        raise HTTPException(401, "Log in first")
    if request.method not in SAFE_METHODS and not same_origin(request):
        raise HTTPException(403, "Cross-site request refused")


class LoginIn(BaseModel):
    password: str


class Me(BaseModel):
    owner: bool


@public_router.post("/login", dependencies=[Depends(login_limit)])
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    settings: HubSettings = Depends(get_settings),
    security: SecurityLog = Depends(get_security_log),
) -> Me:
    ip = client_ip(request)
    if not _reachable(request, settings):
        security.record("owner_blocked", ip, "login")
        raise HTTPException(404)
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
        # Owners log in over plain http on the LAN or tailnet, where browsers drop a Secure cookie. It only
        # matters when owner pages are allowed over the internet.
        secure=settings.owner_over_internet and settings.public_url.startswith("https"),
    )
    return Me(owner=True)


@public_router.post("/logout")
def logout(response: Response) -> Me:
    response.delete_cookie(COOKIE)
    return Me(owner=False)


@public_router.get("/me")
def me(request: Request, settings: HubSettings = Depends(get_settings)) -> Me:
    owner = _reachable(request, settings) and (_bearer_ok(request, settings) or _cookie_ok(request, settings))
    return Me(owner=owner)
