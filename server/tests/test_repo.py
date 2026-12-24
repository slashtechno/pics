"""Checks on the repo itself: migrations run both ways and match the models, generated files are current."""

import ast
import json
from datetime import date
from pathlib import Path

import anyio
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import QueuePool

import pics.hub.models  # noqa: F401  registers every table on Base.metadata
from pics.gen import generate
from pics.hub.backup import daily_backup, is_sound
from pics.hub.db import MIGRATIONS_DIR as MIGRATIONS
from pics.hub.db import Base, dbmate, make_engine, migrate


def _roll_back_past(data_dir, version: str) -> None:
    """Undo `version` and every migration after it, so a test of one migration doesn't assume it is the newest."""
    for _ in [m for m in MIGRATIONS.glob("*.sql") if m.name.split("_")[0] >= version]:
        dbmate(data_dir, "rollback")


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
    assert generate(check=True) == 0, "run `uv run --project server pics gen`"


def test_daily_backup_is_written_once_and_pruned(tmp_path):
    migrate(tmp_path)
    days = [date(2026, 10, d) for d in (1, 2, 3, 4)]
    assert [daily_backup(tmp_path, keep=3, today=d) for d in days] == [True] * 4
    assert daily_backup(tmp_path, keep=3, today=days[-1]) is False  # idempotent within a day
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert kept == ["pics-2026-10-02.db", "pics-2026-10-03.db", "pics-2026-10-04.db"]
    restored = create_engine(f"sqlite:///{tmp_path / 'backups' / kept[0]}")
    assert "photos" in inspect(restored).get_table_names()


def test_an_empty_or_damaged_snapshot_is_written_again(tmp_path):
    migrate(tmp_path)
    day = date(2026, 10, 1)
    daily_backup(tmp_path, keep=3, today=day)
    snap = tmp_path / "backups" / "pics-2026-10-01.db"
    for bad in (b"", b"this is not a database" * 100):
        snap.write_bytes(bad)
        assert daily_backup(tmp_path, keep=3, today=day) is True
        assert is_sound(snap)
    assert [f.name for f in snap.parent.iterdir()] == [snap.name]  # no -wal or -shm left beside it


def test_no_test_is_accidentally_a_fixture():
    """A `def test_*` carrying @pytest.fixture is collected as a fixture, so it never runs and
    pytest reports no error."""
    offenders = []
    test_files = sorted(Path(__file__).parent.glob("test_*.py"))
    assert test_files, "found no test files to check"
    for path in test_files:
        tree = ast.parse(path.read_text())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                for dec in node.decorator_list:
                    name = ast.unparse(dec)
                    if "fixture" in name:
                        offenders.append(f"{path}:{node.lineno} {node.name} ({name})")
    assert offenders == []


# The columns these tables had when the migrations below were written: today's models may have others
EVENT = "INSERT INTO events (id, name, date, folder, share_token, visibility) VALUES (:id, 'E', '2026-10-02', :folder, :folder, 'link')"
PHOTO = """INSERT INTO photos (id, event_id, stem, camera, serial, camera_rating, rating, exposure, mean_luma, sharpness, dhash)
    VALUES (:id, 1, 'S', 'C', '1', 0, 0, 'ok', 1, 1, 0)"""
FILE = """INSERT INTO photo_files (id, photo_id, kind, name, size, sha256, state, path, trash_path)
    VALUES (:id, :photo, :kind, 'f', 1, :sha, :state, :path, :trash_path)"""


def test_the_db_pool_is_never_the_bottleneck(tmp_path):
    """A pool smaller than the threadpool that runs the endpoints turns a burst of requests, such as a gallery
    loading its thumbnails, into 30 s timeouts."""
    async def anyio_ceiling() -> int:
        return anyio.to_thread.current_default_thread_limiter().total_tokens

    pool = make_engine(tmp_path).pool
    assert isinstance(pool, QueuePool)
    assert pool.size() + pool._max_overflow >= anyio.run(anyio_ceiling)


def test_the_address_merge_keeps_links_that_were_already_handed_out(tmp_path):
    """An event whose name had taken over the link must still answer to the random link that came before it, and
    aliases must survive. Links people already hold are what this migration could lose."""
    migrate(tmp_path)
    _roll_back_past(tmp_path, "20261004200000")
    engine = make_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO events (name, date, folder, share_token, slug, slug_aliases, visibility) VALUES "
                "('Named', '2026-10-02', '/photos/named', 'RaNd0m-ToKen', 'named-2026', ',old-one,', 'link'),"
                "('Bare', '2026-10-03', '/photos/bare', 'An0ther-ToKen', NULL, '', 'link')"
            )
        )
    migrate(tmp_path)
    with engine.connect() as conn:
        # share_token is the column the address lives in (the model maps it to `address`)
        rows = dict(conn.execute(text("SELECT name, share_token || '|' || aliases FROM events")).all())
    assert rows == {"Named": "named-2026|RaNd0m-ToKen,old-one", "Bare": "An0ther-ToKen|"}


def test_the_relative_paths_migration_strips_a_nested_volume(tmp_path):
    migrate(tmp_path)
    _roll_back_past(tmp_path, "20261106120000")
    engine = make_engine(tmp_path)
    folder = "/apps/pics/photos/2026-10-03 Game"
    file = {"photo": 1, "trash_path": None}
    with engine.begin() as conn:
        conn.execute(text(EVENT), [{"id": 1, "folder": folder}, {"id": 2, "folder": "/apps/pics/photos/.canary"}])
        conn.execute(text(PHOTO), {"id": 1})
        conn.execute(
            text(FILE),
            [
                {**file, "id": 7, "kind": "jpeg", "sha": "s1", "state": "present", "path": f"{folder}/A.JPG"},
                {**file, "id": 8, "kind": "raw", "sha": "s2", "state": "trashed", "path": f"{folder}/A.NEF",
                 "trash_path": "/apps/pics/trash/2026-10-03 Game/8-A.NEF"},
            ],
        )
    migrate(tmp_path)
    with engine.connect() as conn:
        assert set(conn.execute(text("SELECT folder FROM events")).scalars()) == {"2026-10-03 Game", ".canary"}
        assert conn.execute(text("SELECT id, path, trash_path FROM photo_files ORDER BY id")).all() == [
            (7, "2026-10-03 Game/A.JPG", None),
            (8, "2026-10-03 Game/A.NEF", "2026-10-03 Game/8-A.NEF"),
        ]


def test_the_profile_links_migration_turns_website_and_instagram_into_links(tmp_path):
    migrate(tmp_path)
    _roll_back_past(tmp_path, "20261106130000")  # back to one website + one Instagram
    engine = make_engine(tmp_path)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO runtime_settings (id, website, instagram) VALUES (1, 'https://www.example.com/', 'instagram.com/you')"))
    migrate(tmp_path)
    with engine.begin() as conn:
        links = conn.execute(text("SELECT links FROM runtime_settings")).scalar_one()
    assert json.loads(links) == [
        {"text": "example.com", "url": "https://example.com", "watermark": True},
        {"text": "@you", "url": "https://instagram.com/you", "watermark": True},
    ]


def test_the_purged_files_migration_turns_fully_deleted_photos_into_hashes(tmp_path):
    """A photo whose every file was purged goes with what hangs off it, and its hashes are kept. A photo with a file
    left stays."""
    migrate(tmp_path)
    _roll_back_past(tmp_path, "20261119120000")
    engine = make_engine(tmp_path)
    file = {"path": None, "trash_path": None}
    with engine.begin() as conn:
        conn.execute(text(EVENT), {"id": 1, "folder": "e"})
        conn.execute(text(PHOTO), [{"id": 1}, {"id": 2}])
        conn.execute(
            text(FILE),
            [
                {**file, "id": 1, "photo": 1, "kind": "jpeg", "sha": "a", "state": "deleted"},
                {**file, "id": 2, "photo": 1, "kind": "raw", "sha": "b", "state": "deleted"},
                {**file, "id": 3, "photo": 2, "kind": "jpeg", "sha": "c", "state": "deleted"},
                {**file, "id": 4, "photo": 2, "kind": "raw", "sha": "d", "state": "trashed"},
            ],
        )
        conn.execute(text("INSERT INTO photo_numbers (photo_id, number) VALUES (1, '7'), (2, '8')"))
        conn.execute(text("INSERT INTO stats (event_id, photo_id, day, kind, label, count) VALUES (1, 1, '2026-10-02', 'view', '', 4), (1, 2, '2026-10-02', 'view', '', 5)"))
        conn.execute(text("UPDATE events SET cover_photo_id = 1"))
    migrate(tmp_path)
    with engine.connect() as conn:
        one = lambda sql: conn.execute(text(sql)).scalars().all()  # noqa: E731
        assert one("SELECT id FROM photos") == [2]
        assert sorted(one("SELECT sha256 FROM purged_files")) == ["a", "b"]
        assert one("SELECT photo_id FROM photo_numbers") == [2]
        assert one("SELECT photo_id FROM stats") == [2]
        assert one("SELECT cover_photo_id FROM events") == [None]
