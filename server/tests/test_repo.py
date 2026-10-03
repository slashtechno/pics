"""Checks on the repo itself: migrations run both ways and match the models, generated files are current."""

from datetime import date

from sqlalchemy import create_engine, inspect

import proofs.hub.models  # noqa: F401  registers every table on Base.metadata
from proofs import _gen
from proofs.hub.backup import daily_backup
from proofs.hub.db import Base, dbmate, make_engine, migrate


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
    assert _gen(check=True) == 0, "run `uv run proofs gen`"


def test_daily_backup_is_written_once_and_pruned(tmp_path):
    migrate(tmp_path)
    days = [date(2026, 10, d) for d in (1, 2, 3, 4)]
    assert [daily_backup(tmp_path, keep=3, today=d) for d in days] == [True] * 4
    assert daily_backup(tmp_path, keep=3, today=days[-1]) is False  # idempotent within a day
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert kept == ["proofs-2026-10-02.db", "proofs-2026-10-03.db", "proofs-2026-10-04.db"]
    restored = create_engine(f"sqlite:///{tmp_path / 'backups' / kept[0]}")
    assert "photos" in inspect(restored).get_table_names()
