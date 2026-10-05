"""Fixes to the core modules: rate-limit peer trust, the trash-delete guard, missing-database
commands, the security events limit, and an empty URL setting."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from pics import main
from pics.hub import ratelimit
from pics.hub.ratelimit import RateLimit, client_ip, reset_limits
from pics.net import first_reachable
from pics.storage import StorageError, open_storage

LOGIN = "/api/auth/login"
WRONG = {"password": "not-the-password"}


class FakeRequest:
    def __init__(self, host: str | None, header: str | None = None) -> None:
        self.headers = {"cf-connecting-ip": header} if header else {}
        self.client = type("Peer", (), {"host": host})() if host is not None else None


def test_a_forged_header_from_an_untrusted_peer_does_not_dodge_the_login_limit(hub):
    stranger = TestClient(hub.app, client=("93.184.216.34", 5000))
    codes = [
        stranger.post(LOGIN, json=WRONG, headers={"CF-Connecting-IP": f"198.51.100.{i}"}).status_code for i in range(6)
    ]
    assert codes == [401] * 5 + [429]


def test_a_tunnel_on_a_private_address_is_believed(hub):
    tunnel = TestClient(hub.app, client=("172.18.0.2", 5000))
    codes = [
        tunnel.post(LOGIN, json=WRONG, headers={"CF-Connecting-IP": f"198.51.100.{i}"}).status_code for i in range(7)
    ]
    assert codes == [401] * 7  # seven different visitors, one attempt each


@pytest.mark.parametrize("peer", ["127.0.0.1", "::1", "10.0.0.5", "192.168.1.9", "172.18.0.2"])
def test_loopback_and_private_peers_are_trusted(peer):
    assert client_ip(FakeRequest(peer, "198.51.100.7")) == "198.51.100.7"


@pytest.mark.parametrize("peer", ["93.184.216.34", "8.8.8.8", "2606:4700::1111", "testclient"])
def test_other_peers_are_not(peer):
    assert client_ip(FakeRequest(peer, "198.51.100.7")) == peer


def test_an_idle_address_is_forgotten(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    limit = RateLimit(3, 60, "downloads")
    limit.wait(FakeRequest("10.0.0.1", "198.51.100.1"))
    now[0] += 120
    limit.wait(FakeRequest("10.0.0.1", "198.51.100.2"))
    assert list(limit._hits) == ["198.51.100.2"]
    reset_limits()


def test_delete_refuses_a_dotdot_path_and_sends_nothing(cp_settings, monkeypatch):
    cp = open_storage(cp_settings)
    sent = []
    monkeypatch.setattr(cp._http, "post", lambda *a, **k: sent.append(a))
    with pytest.raises(StorageError):
        cp.delete(f"{cp_settings.trash_root}/../../photos/a.jpg")
    assert sent == []


def test_snapshot_and_verify_refuse_a_missing_database(hub_settings, tmp_path, monkeypatch):
    monkeypatch.setattr("pics.config.hub_settings", lambda: hub_settings)
    with pytest.raises(SystemExit, match="no database"):
        main(["snapshot-db", str(tmp_path / "out.db")])
    with pytest.raises(SystemExit, match="no database"):
        main(["verify", str(tmp_path / "a.jpg")])
    assert not (hub_settings.data_dir / "pics.db").exists()


def test_snapshot_closes_both_connections_when_the_copy_fails(tmp_path, monkeypatch):
    from pics.hub import backup

    (tmp_path / "pics.db").write_bytes(b"")
    opened = []
    real_connect = sqlite3.connect

    class Conn:
        def __init__(self, real):
            self.real, self.closed = real, False
            opened.append(self)

        def backup(self, _):
            raise RuntimeError("disk full")

        def close(self):
            self.closed = True
            self.real.close()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(backup.sqlite3, "connect", lambda p: Conn(real_connect(p)))
    with pytest.raises(RuntimeError):
        backup.snapshot(tmp_path, tmp_path / "out" / "x.db")
    assert len(opened) == 2 and all(c.closed for c in opened)


def test_a_negative_events_limit_is_refused(hub):
    assert hub.get("/api/security/events", params={"limit": -1}).status_code == 422
    assert hub.get("/api/security/events", params={"limit": 1001}).status_code == 422
    assert hub.get("/api/security/events", params={"limit": 5}).status_code == 200


def test_an_empty_url_setting_says_so(cp_settings):
    with pytest.raises(ValueError, match="no URL"):
        first_reachable([])
    with pytest.raises(ValueError, match="no URL"):
        open_storage(cp_settings.model_copy(update={"url": "  "}))
