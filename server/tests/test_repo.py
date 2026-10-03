"""Checks on the repo itself: migrations run both ways, generated files are current."""

from alembic import command
from sqlalchemy import inspect

from proofs import _gen
from proofs.hub.db import alembic_config, make_engine


def test_migrations_run_down_and_up(tmp_path):
    engine = make_engine(tmp_path)
    cfg = alembic_config(engine)
    command.upgrade(cfg, "head")
    assert "photos" in inspect(engine).get_table_names()
    command.downgrade(cfg, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(cfg, "head")


def test_generated_files_are_current():
    assert _gen(check=True) == 0, "run `uv run proofs gen`"
