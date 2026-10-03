"""Checks on the repo itself: migrations run both ways and match the models, generated files are current."""

from sqlalchemy import inspect

import proofs.hub.models  # noqa: F401  registers every table on Base.metadata
from proofs import _gen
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
