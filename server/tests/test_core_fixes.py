"""Fixes to the core modules: the trash-delete guard, missing-database
commands, the security events limit, and an empty URL setting."""

import sqlite3

import pytest

from pics import main
from pics.net import first_reachable
from pics.storage import StorageError, open_storage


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
