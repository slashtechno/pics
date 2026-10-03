"""Owner login. One password; the browser gets a signed cookie, the importer sends a bearer token."""

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel

from proofs.config import HubSettings
from proofs.hub.deps import get_settings
from proofs.hub.ratelimit import RateLimit

COOKIE = "proofs_session"
SESSION_DAYS = 30

public_router = APIRouter(prefix="/auth", tags=["auth"])


def _signer(settings: HubSettings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="owner-session")


def is_owner(request: Request, settings: HubSettings) -> bool:
    bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
    if bearer and hmac.compare_digest(bearer, settings.password):
        return True
    try:
        _signer(settings).loads(request.cookies.get(COOKIE, ""), max_age=SESSION_DAYS * 86400)
        return True
    except BadSignature:
        return False


def require_owner(request: Request, settings: HubSettings = Depends(get_settings)) -> None:
    if not is_owner(request, settings):
        raise HTTPException(401, "Log in first")


class LoginIn(BaseModel):
    password: str


class Me(BaseModel):
    owner: bool


@public_router.post("/login", dependencies=[Depends(RateLimit(10, 60))])
def login(body: LoginIn, response: Response, settings: HubSettings = Depends(get_settings)) -> Me:
    if not hmac.compare_digest(body.password, settings.password):
        raise HTTPException(401, "Wrong password")
    response.set_cookie(
        COOKIE,
        _signer(settings).dumps("owner"),
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.public_url.startswith("https"),
    )
    return Me(owner=True)


@public_router.post("/logout")
def logout(response: Response) -> Me:
    response.delete_cookie(COOKIE)
    return Me(owner=False)


@public_router.get("/me")
def me(request: Request, settings: HubSettings = Depends(get_settings)) -> Me:
    return Me(owner=is_owner(request, settings))
