"""Security boundaries and alerts. Alerts go through a real Apprise json:// webhook to a local listener."""

import json
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from pics.config import HubSettings
from pics.hub.app import PUBLIC_API_PREFIXES, create_app
from pics.hub.events.models import Event
from pics.hub.security.guards import _AI_PATTERN, AI_CRAWLERS
from pics.hub.security.log import SecurityEvent
from tests.conftest import OWNER_PW, free_port, textured_jpeg
from tests.helpers import register, store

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


def test_owner_pages_exist_wherever_the_hub_is_reachable(hub):
    # The hub can't tell a proxy request from a LAN one, so the password is the boundary (docs/security.md)
    assert hub.get("/api/events", headers=TUNNEL).status_code == 200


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
    assert alerting_hub.get(f"/api/share/{canary.address}").status_code == 404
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


@pytest.fixture(params=["Europe/Berlin", "America/New_York"])
def server_zone(request, monkeypatch):
    monkeypatch.setenv("TZ", request.param)
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_alert_windows_and_times_do_not_depend_on_the_servers_zone(hub, server_zone):
    """The database writes `at` in UTC; the rule's window and the browser both have to read it as UTC."""
    log = hub.app.state.security
    log.record("canary_link", "198.51.100.7")
    with hub.app.state.sessions() as db:
        two_hours_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=2)
        db.add_all(SecurityEvent(kind="bad_token", ip="198.51.100.7", detail="", at=two_hours_ago) for _ in range(30))
        db.commit()
    log.record("bad_token", "198.51.100.7")  # the other thirty are outside the hour
    events = hub.get("/api/security/events").json()
    assert (events[0]["kind"], events[0]["alerted"]) == ("bad_token", False)
    assert (events[-1]["kind"], events[-1]["alerted"]) == ("canary_link", True)
    assert abs(datetime.fromisoformat(events[-1]["at"]) - datetime.now(UTC)) < timedelta(minutes=1)


def test_guessing_links_is_logged_but_one_guess_is_no_alert(hub, anon):
    anon.get("/api/share/not-a-real-token")
    assert [(e["kind"], e["alerted"]) for e in hub.get("/api/security/events").json()] == [("bad_token", False)]


def test_the_event_that_meets_a_rule_is_marked(alerting_hub, webhook):
    r = alerting_hub.post("/api/auth/login", json={"password": OWNER_PW})
    assert r.status_code == 200, r.text
    owner = TestClient(alerting_hub.app, headers={"Authorization": f"Bearer {OWNER_PW}"})
    events = {e["kind"]: e["alerted"] for e in owner.get("/api/security/events").json()}
    assert events == {"login_ok": False, "login_new_ip": True}


def test_login_cookie_works_per_site_samesite(hub_settings, cp_settings):
    # No Secure flag: the owner logs in over plain http on the LAN or tailnet, and a Secure cookie set
    # there is never sent back over http — login would look like it works and then bounce to the form.
    settings = hub_settings.model_copy(update={"public_url": "https://pics.example.com"})
    client = TestClient(create_app(settings, cp_settings, start_background=False))
    cookie = client.post("/api/auth/login", json={"password": OWNER_PW}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie


def test_a_password_change_ends_the_sessions_it_vouched_for(hub_settings, cp_settings):
    client = TestClient(create_app(hub_settings, cp_settings, start_background=False))
    client.post("/api/auth/login", json={"password": OWNER_PW})
    assert client.get("/api/events").status_code == 200
    changed = hub_settings.model_copy(update={"password": "a-different-owner-password"})
    after = TestClient(create_app(changed, cp_settings, start_background=False))
    after.cookies.update(client.cookies)  # the old cookie, sent to the hub with the new password
    assert after.get("/api/events").status_code == 401


def test_ai_crawlers_are_refused_and_not_just_robots_txted(hub):
    # robots.txt is a politeness signal; this is enforcement: same list, refused on every route
    for ua in ("GPTBot", "claudebot/1.0", "Mozilla/5.0 (compatible; Bytespider; spider@bytedance.com)"):
        assert hub.get("/e/whatever", headers={"User-Agent": ua}).status_code == 403
    for ua in ("Mozilla/5.0 (Macintosh) Safari", "Googlebot/2.1"):  # browsers and search engines pass
        assert hub.get("/api/auth/me", headers={"User-Agent": ua}).status_code == 200


def test_the_guest_surface_has_no_owner_routes(hub, guest, event, storage, tmp_path):
    """The tunnel points at this app: everything on it is public by construction."""
    pid = register(hub, event["id"], stem="G", sha="g", shared=True)
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg())
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True})
    token = event["address"]

    assert guest.get(f"/api/share/{token}/gallery").status_code == 200  # the guest surface works
    assert guest.get("/api/discoverable").status_code == 200
    assert guest.get("/api/events").status_code == 404  # no owner routes exist here at all
    assert guest.get(f"/api/events/{event['id']}/photos").status_code == 404
    assert guest.post("/api/auth/login", json={"password": OWNER_PW}).status_code in (404, 405)  # no login here
    assert guest.get("/api/auth/me").json() == {"owner": False, "public_surface": True, "oidc": False}
    assert guest.get("/login", follow_redirects=False).status_code in (302, 307)  # no login form here


def test_robots_txt_and_the_hub_refuse_the_same_crawlers():
    """The politeness file and the enforcement list are two copies of one list: a crawler added to
    one but not the other is a silent hole, so this pins them together."""
    robots = (Path(__file__).resolve().parents[2] / "web" / "static" / "robots.txt").read_text()
    listed = {line.split(":", 1)[1].strip() for line in robots.splitlines() if line.lower().startswith("user-agent:")}
    assert listed, "robots.txt lists no crawlers at all"
    assert set(AI_CRAWLERS) - listed == set()
    # A match, not equality: the hub refuses by substring, so "Applebot" covers robots.txt's Applebot-Extended
    assert [ua for ua in sorted(listed) if not _AI_PATTERN.search(ua)] == []


def test_every_route_on_the_guest_surface_is_a_public_one(guest):
    """The structural half of the exposure model: the guest app's whole route table must be public
    routes. A future owner route added to it fails here, without anyone updating a list."""
    paths = list(guest.app.openapi()["paths"])
    # Only meaningful while the sweep can actually see the routes (openapi_url is off for guests)
    assert "/api/share/{address}/gallery" in paths and "/api/discoverable" in paths
    leaked = [route for route in paths if not route.startswith(PUBLIC_API_PREFIXES)]
    assert leaked == []


def test_every_non_public_route_requires_login(anon):
    checked = 0
    for route, methods in anon.app.openapi()["paths"].items():
        if route.startswith(PUBLIC_API_PREFIXES):
            continue
        path = re.sub(r"\{[^}]+\}", "1", route)
        for method in methods:
            assert anon.request(method, path).status_code == 401, f"{method} {route} is open"
            checked += 1
    assert checked > 10


def test_login_cookie_grants_owner(hub, anon):
    for wrong in ("nope", "é"):
        assert anon.post("/api/auth/login", json={"password": wrong}).status_code == 401
    assert [e["kind"] for e in hub.get("/api/security/events").json()] == ["login_failed"] * 2
    assert anon.post("/api/auth/login", json={"password": OWNER_PW}).status_code == 200
    assert anon.get("/api/events").status_code == 200


def test_the_profile_endpoint_tells_guests_who_to_credit(guest):
    """On the public surface, where the home page lives."""
    body = guest.get("/api/profile").json()
    assert body == {
        "links": [
            {"text": "example.com", "url": "https://example.com"},
            {"text": "@tester", "url": "https://instagram.com/tester"},
        ]
    }


def test_a_negative_events_limit_is_refused(hub):
    assert hub.get("/api/security/events", params={"limit": -1}).status_code == 422
    assert hub.get("/api/security/events", params={"limit": 1001}).status_code == 422
    assert hub.get("/api/security/events", params={"limit": 5}).status_code == 200


def test_wrong_credentials_get_a_401_on_an_owner_route(anon):
    assert anon.get("/api/events", headers={"Authorization": "Bearer not-the-password"}).status_code == 401
    assert anon.get("/api/events", headers={"Authorization": "Bearer é".encode("latin-1")}).status_code == 401
    assert anon.get("/api/events", headers={"Authorization": f"Basic {OWNER_PW}"}).status_code == 401
    anon.cookies.set("pics_session", "not-a-signed-cookie")
    assert anon.get("/api/events").status_code == 401
    anon.cookies.clear()
    assert anon.get("/api/events", headers={"Authorization": f"Bearer {OWNER_PW}"}).status_code == 200
