"""Owner login through an OpenID Connect provider. The provider is faked here: these tests never call the network."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from pics.config import HubSettings
from pics.hub.app import create_app
from tests.conftest import OWNER_PW, free_port

OIDC = {
    "oidc_issuer": "https://auth.example",
    "oidc_client_id": "pics",
    "oidc_client_secret": "client-secret",
    "oidc_redirect_url": "https://pics.example/api/auth/oidc/callback",
    "oidc_users": "owner second",
}
# Given to the real Authlib client as already loaded, so nothing goes to the network
DISCOVERY = {
    "_loaded_at": 0,
    "authorization_endpoint": "https://auth.example/authorize",
    "token_endpoint": "https://auth.example/token",
    "issuer": "https://auth.example",
    "response_types_supported": ["code"],
    "subject_types_supported": ["public"],
    "id_token_signing_alg_values_supported": ["RS256"],
}


class FakeClient:
    """Stands in for the token exchange; the login route uses the real Authlib client below."""

    def __init__(self, userinfo: dict):
        self.userinfo = userinfo

    async def authorize_access_token(self, request):
        return {"userinfo": self.userinfo}


class FakeOAuth:
    def __init__(self, userinfo: dict):
        self.oidc = FakeClient(userinfo)


@pytest.fixture
def oidc_hub(hub_settings, cp_settings):
    settings = hub_settings.model_copy(update=OIDC)
    return TestClient(create_app(settings, cp_settings, start_background=False))


def test_oidc_is_off_by_default_and_its_routes_answer_404(anon):
    assert anon.get("/api/auth/oidc/login").status_code == 404
    assert anon.get("/api/auth/oidc/callback").status_code == 404
    assert anon.get("/api/auth/me").json() == {"owner": False, "public_surface": False, "oidc": False}


def test_a_partial_oidc_setting_stops_the_hub_at_start():
    with pytest.raises(ValidationError, match="or none"):
        HubSettings(
            password=OWNER_PW,
            secret_key="test-secret-key-that-is-long-enough-to-pass",
            oidc_issuer="https://auth.example",
        )


def test_me_tells_the_login_page_to_offer_the_button(oidc_hub):
    assert oidc_hub.get("/api/auth/me").json() == {"owner": False, "public_surface": False, "oidc": True}


def test_the_password_and_bearer_login_still_work_with_oidc_on(oidc_hub):
    assert oidc_hub.post("/api/auth/login", json={"password": OWNER_PW}).status_code == 200
    assert oidc_hub.get("/api/events").status_code == 200
    importer = TestClient(oidc_hub.app, headers={"Authorization": f"Bearer {OWNER_PW}"})
    assert importer.get("/api/events").status_code == 200


def test_the_login_route_starts_the_provider_round_trip_and_keeps_state(oidc_hub):
    oidc_hub.app.state.oauth.oidc.server_metadata = DISCOVERY
    r = oidc_hub.get("/api/auth/oidc/login", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"].startswith("https://auth.example/authorize?")
    assert "redirect_uri=https%3A%2F%2Fpics.example%2Fapi%2Fauth%2Foidc%2Fcallback" in r.headers["location"]
    assert "state=" in r.headers["location"]
    # Authlib keeps the state and nonce here; the callback can only finish the round trip with it.
    assert "pics_oidc=" in r.headers["set-cookie"]


def test_without_a_redirect_url_the_callback_is_the_address_the_browser_used(hub_settings, cp_settings):
    settings = hub_settings.model_copy(update={**OIDC, "oidc_redirect_url": None})
    client = TestClient(create_app(settings, cp_settings, start_background=False))
    client.app.state.oauth.oidc.server_metadata = DISCOVERY
    r = client.get(
        "/api/auth/oidc/login",
        headers={"host": "photos.example", "x-forwarded-proto": "https"},
        follow_redirects=False,
    )
    assert "redirect_uri=https%3A%2F%2Fphotos.example%2Fapi%2Fauth%2Foidc%2Fcallback" in r.headers["location"]
    r = client.get("/api/auth/oidc/login", headers={"host": "nas.local:8100"}, follow_redirects=False)
    assert "redirect_uri=http%3A%2F%2Fnas.local%3A8100%2Fapi%2Fauth%2Foidc%2Fcallback" in r.headers["location"]


@pytest.mark.parametrize("userinfo", [{"preferred_username": "owner"}, {"preferred_username": "second"}])
def test_the_callback_for_a_listed_user_sets_the_owner_cookie(oidc_hub, userinfo):
    oidc_hub.app.state.oauth = FakeOAuth(userinfo)
    r = oidc_hub.get("/api/auth/oidc/callback", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "pics_session=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "secure" not in cookie  # same flag reasoning as the password login
    assert oidc_hub.get("/api/events").status_code == 200


def test_the_callback_refuses_another_account(oidc_hub):
    oidc_hub.app.state.oauth = FakeOAuth({"email": "friend@example.com", "preferred_username": "friend"})
    r = oidc_hub.get("/api/auth/oidc/callback", follow_redirects=False)
    assert r.headers["location"] == "/login?error=refused"
    assert "pics_session" not in r.headers.get("set-cookie", "")
    assert oidc_hub.get("/api/events").status_code == 401
    owner = TestClient(oidc_hub.app, headers={"Authorization": f"Bearer {OWNER_PW}"})
    assert [e["kind"] for e in owner.get("/api/security/events").json()] == ["login_failed"]


def test_an_email_in_the_list_matches_nobody(hub_settings, cp_settings):
    # The list holds user names
    settings = hub_settings.model_copy(update={**OIDC, "oidc_users": "owner@example.com"})
    client = TestClient(create_app(settings, cp_settings, start_background=False))
    client.app.state.oauth = FakeOAuth({"email": "owner@example.com", "preferred_username": "owner"})
    r = client.get("/api/auth/oidc/callback", follow_redirects=False)
    assert r.headers["location"] == "/login?error=refused"
    assert "pics_session" not in r.headers.get("set-cookie", "")
    assert client.get("/api/events").status_code == 401


def test_the_guest_surface_offers_no_oidc_route(guest):
    assert guest.get("/api/auth/oidc/login").status_code == 404
    assert guest.get("/api/auth/oidc/callback").status_code == 404


def test_a_callback_without_a_valid_state_is_refused(hub_settings, cp_settings):
    # The real Authlib client (no fake): a forged callback has no state cookie, so it must not log anyone in.
    settings = hub_settings.model_copy(update=OIDC)
    client = TestClient(create_app(settings, cp_settings, start_background=False))
    r = client.get("/api/auth/oidc/callback?code=x&state=forged", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login?error=expired"
    assert "pics_session" not in r.cookies


def test_a_provider_that_is_down_sends_the_browser_back_to_the_password_form(hub_settings, cp_settings):
    settings = hub_settings.model_copy(update={**OIDC, "oidc_issuer": f"http://127.0.0.1:{free_port()}"})
    client = TestClient(create_app(settings, cp_settings, start_background=False))
    r = client.get("/api/auth/oidc/login", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login?error=unavailable"
