"""Security boundaries and alerts. Alerts go through a real Apprise json:// webhook to a local listener."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from proofs.config import HubSettings
from proofs.hub.app import create_app
from proofs.hub.events.models import Event
from tests.conftest import OWNER_PW, free_port

TUNNEL = {"CF-Connecting-IP": "203.0.113.9"}


@pytest.fixture
def webhook():
    """Collects alert bodies Apprise posts."""
    received: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    port = free_port()
    server = HTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"json://127.0.0.1:{port}/alert", received
    server.shutdown()


@pytest.fixture
def alerting_hub(hub_settings, cp_settings, webhook):
    settings = hub_settings.model_copy(update={"alert_urls": webhook[0]})
    return TestClient(create_app(settings, cp_settings, start_background=False))


def wait_for_alert(received, count=1):
    for _ in range(50):
        if len(received) >= count:
            return received
        threading.Event().wait(0.1)
    raise AssertionError(f"expected {count} alert(s), got {received}")


def test_weak_secrets_refused():
    with pytest.raises(ValidationError):
        HubSettings(password="short", secret_key="x" * 40)
    with pytest.raises(ValidationError):
        HubSettings(password="long-enough-password", secret_key="short")


def test_owner_pages_do_not_exist_through_the_tunnel(hub, anon):
    assert hub.get("/api/events", headers=TUNNEL).status_code == 404  # even with the right password
    assert anon.post("/api/auth/login", json={"password": OWNER_PW}, headers=TUNNEL).status_code == 404
    assert (
        anon.post(
            "/api/auth/login", json={"password": OWNER_PW}, headers={"X-Forwarded-For": "192.168.1.5"}
        ).status_code
        == 404
    )  # forged LAN address
    events = hub.get("/api/security/events").json()
    assert {e["kind"] for e in events} == {"owner_blocked"}


def test_owner_over_internet_is_opt_in(hub_settings, cp_settings):
    app = create_app(hub_settings.model_copy(update={"owner_over_internet": True}), cp_settings, start_background=False)
    client = TestClient(app, headers={"Authorization": f"Bearer {OWNER_PW}", **TUNNEL})
    assert client.get("/api/events").status_code == 200


def test_cookie_writes_need_same_origin(anon):
    anon.post("/api/auth/login", json={"password": OWNER_PW})
    body = {"name": "x", "date": "2026-10-03"}
    assert anon.post("/api/events", json=body).status_code == 403
    assert anon.post("/api/events", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert anon.post("/api/events", json=body, headers={"Origin": "http://testserver"}).status_code == 200


def test_security_headers(anon):
    r = anon.get("/api/auth/me")
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert '"openapi"' not in anon.get("/openapi.json").text  # the API schema isn't published


def test_canary_link_alerts_and_stays_hidden(alerting_hub, webhook, hub_settings):
    with alerting_hub.app.state.sessions() as db:
        canary = db.scalar(select(Event).where(Event.is_canary))
    assert alerting_hub.get(f"/api/share/{canary.share_token}").status_code == 404
    assert "leaked" in wait_for_alert(webhook[1])[0]["message"]
    owner = TestClient(alerting_hub.app, headers={"Authorization": f"Bearer {OWNER_PW}"})
    assert all(e["name"] != canary.name for e in owner.get("/api/events").json())
    assert owner.get(f"/api/events/{canary.id}").status_code == 404


def test_login_alerts(alerting_hub, webhook):
    alerting_hub.post("/api/auth/login", json={"password": OWNER_PW})
    assert "new IP" in wait_for_alert(webhook[1])[0]["message"]
    alerting_hub.post("/api/auth/login", json={"password": OWNER_PW})  # same IP: no second alert
    for _ in range(5):
        alerting_hub.app.state.security.record("login_failed", "198.51.100.7")
    messages = [a["message"] for a in wait_for_alert(webhook[1], 2)]
    assert len(messages) == 2 and "failed" in messages[1]


def test_guessing_links_is_logged_but_one_guess_is_no_alert(hub, anon):
    anon.get("/api/share/not-a-real-token")
    assert [(e["kind"], e["alerted"]) for e in hub.get("/api/security/events").json()] == [("bad_token", False)]


def test_the_event_that_meets_a_rule_is_marked(alerting_hub, webhook):
    r = alerting_hub.post("/api/auth/login", json={"password": OWNER_PW})
    assert r.status_code == 200, r.text
    owner = TestClient(alerting_hub.app, headers={"Authorization": f"Bearer {OWNER_PW}"})
    events = {e["kind"]: e["alerted"] for e in owner.get("/api/security/events").json()}
    assert events == {"login_ok": False, "login_new_ip": True}


@pytest.mark.parametrize("over_internet, secure", [(False, False), (True, True)])
def test_login_cookie_works_over_plain_http_on_the_lan(hub_settings, cp_settings, over_internet, secure):
    # The public URL is https, but the owner logs in over http on the LAN or tailnet. A Secure cookie would
    # be dropped by the browser there, so login would look like it works and then bounce back to the form.
    settings = hub_settings.model_copy(
        update={"public_url": "https://pics.example.com", "owner_over_internet": over_internet}
    )
    client = TestClient(create_app(settings, cp_settings, start_background=False))
    cookie = client.post("/api/auth/login", json={"password": OWNER_PW}).headers["set-cookie"].lower()
    assert ("secure" in cookie) is secure
    assert "httponly" in cookie and "samesite=strict" in cookie
