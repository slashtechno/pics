"""Checks on the repo itself: migrations run both ways and match the models, generated files are current."""

import ast
import stat
import sys
from datetime import date
from pathlib import Path

from pydantic_settings import SettingsConfigDict
from sqlalchemy import create_engine, inspect

import pics.hub.models  # noqa: F401  registers every table on Base.metadata
from pics import _gen
from pics.hub.backup import daily_backup
from pics.hub.db import Base, dbmate, make_engine, migrate


def test_migrations_run_down_and_up(tmp_path):
    migrate(tmp_path)
    while "Applied: 0" not in dbmate(tmp_path, "status", "--exit-code=false"):
        dbmate(tmp_path, "rollback")
    assert set(inspect(make_engine(tmp_path)).get_table_names()) == {"schema_migrations"}
    migrate(tmp_path)


def test_migrations_match_the_models(tmp_path):
    # The SQL migrations are hand-written; this catches a model column with no migration, or the reverse
    migrate(tmp_path)
    db = inspect(make_engine(tmp_path))
    for table in Base.metadata.sorted_tables:
        assert {c["name"] for c in db.get_columns(table.name)} == {c.name for c in table.columns}, table.name


def test_generated_files_are_current():
    assert _gen(check=True) == 0, "run `uv run pics gen`"


def test_daily_backup_is_written_once_and_pruned(tmp_path):
    migrate(tmp_path)
    days = [date(2026, 10, d) for d in (1, 2, 3, 4)]
    assert [daily_backup(tmp_path, keep=3, today=d) for d in days] == [True] * 4
    assert daily_backup(tmp_path, keep=3, today=days[-1]) is False  # idempotent within a day
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert kept == ["pics-2026-10-02.db", "pics-2026-10-03.db", "pics-2026-10-04.db"]
    restored = create_engine(f"sqlite:///{tmp_path / 'backups' / kept[0]}")
    assert "photos" in inspect(restored).get_table_names()


def test_settings_come_from_the_toml_file_and_the_environment_wins(tmp_path, monkeypatch):
    from pics.config import CopypartySettings

    file = tmp_path / "config.toml"
    file.write_text(
        '[copyparty]\nurl = "http://from-file:3923"\npassword = "file-pw"\n[hub]\npassword = "ignored here"\n'
    )

    class FromFile(CopypartySettings):
        model_config = SettingsConfigDict(toml_file=file)

    assert (FromFile().url, FromFile().password) == ("http://from-file:3923", "file-pw")
    monkeypatch.setenv("COPYPARTY_URL", "http://from-env:3923")
    assert (FromFile().url, FromFile().password) == ("http://from-env:3923", "file-pw")


def test_warns_when_the_settings_file_is_readable_by_others(tmp_path, monkeypatch, capsys):
    from pics import config

    file = tmp_path / "config.toml"
    file.write_text("")
    monkeypatch.setattr(config, "CONFIG_FILE", file)
    file.chmod(0o644)
    config.warn_if_config_is_readable_by_others()
    assert "chmod 600" in capsys.readouterr().err
    file.chmod(stat.S_IRUSR | stat.S_IWUSR)
    config.warn_if_config_is_readable_by_others()
    assert capsys.readouterr().err == ""


def test_config_command_creates_a_private_starter_file_once(tmp_path, monkeypatch):
    from pics import config

    file = tmp_path / "nested" / "config.toml"
    monkeypatch.setattr(config, "CONFIG_FILE", file)
    assert config.create_config_file() is True
    assert "[copyparty]" in file.read_text()
    if sys.platform != "win32":
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    file.write_text("mine")
    assert config.create_config_file() is False and file.read_text() == "mine"


def test_no_test_is_accidentally_a_fixture():
    """A `def test_*` carrying @pytest.fixture is collected as a fixture, so it never runs — pytest
    reports no error, and a whole guard can go missing (this happened to the route-auth guard)."""
    offenders = []
    for path in sorted(Path("tests").glob("test_*.py")):
        tree = ast.parse(path.read_text())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                for dec in node.decorator_list:
                    name = ast.unparse(dec)
                    if "fixture" in name:
                        offenders.append(f"{path}:{node.lineno} {node.name} ({name})")
    assert offenders == []


def test_the_db_pool_is_never_the_bottleneck(tmp_path):
    """A pool smaller than the threadpool that runs the endpoints turns every burst of requests into
    30s timeouts (a guest gallery loading its thumbnails exhausted 15 connections and 500ed). The pool
    must be able to serve everything the threadpool can run at once."""
    import anyio
    from sqlalchemy.pool import QueuePool

    from pics.hub.db import make_engine

    async def anyio_ceiling() -> int:
        return anyio.to_thread.current_default_thread_limiter().total_tokens

    pool = make_engine(tmp_path).pool
    assert isinstance(pool, QueuePool)
    assert pool.size() + pool._max_overflow >= anyio.run(anyio_ceiling)
