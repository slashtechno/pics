"""Command-line entry points: snapshot-db and verify refuse a missing database, and snapshot closes what it opens."""

import sqlite3

import pytest

from pics import main
from pics.hub import backup


def test_snapshot_and_verify_refuse_a_missing_database(hub_settings, tmp_path, monkeypatch):
    monkeypatch.setattr("pics.config.hub_settings", lambda: hub_settings)
    with pytest.raises(SystemExit, match="no database"):
        main(["snapshot-db", str(tmp_path / "out.db")])
    with pytest.raises(SystemExit, match="no database"):
        main(["verify", str(tmp_path / "a.jpg")])
    assert not (hub_settings.data_dir / "pics.db").exists()


def test_snapshot_closes_both_connections_when_the_copy_fails(tmp_path, monkeypatch):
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


@pytest.mark.parametrize("command", [["reanalyze", "1"], ["reindex"], ["check"]])
def test_importer_side_commands_name_the_missing_settings_instead_of_a_traceback(command, monkeypatch):
    for name in ("IMPORTER_HUB_URL", "IMPORTER_HUB_PASSWORD", "COPYPARTY_URL", "COPYPARTY_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit, match="Missing or invalid settings: .*hub_url"):
        main(command)
