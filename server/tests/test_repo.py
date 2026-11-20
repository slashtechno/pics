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
from pics.hub import db as dbmod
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
    assert generate(check=True) == 0, "run `uv run pics gen`"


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


def test_no_test_is_accidentally_a_fixture():
    """A `def test_*` carrying @pytest.fixture is collected as a fixture, so it never runs — pytest
    reports no error, and a whole guard can go missing (this happened to the route-auth guard)."""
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


def test_the_db_pool_is_never_the_bottleneck(tmp_path):
    """A pool smaller than the threadpool that runs the endpoints turns every burst of requests into
    30s timeouts (a guest gallery loading its thumbnails exhausted 15 connections and 500ed). The pool
    must be able to serve everything the threadpool can run at once."""
    async def anyio_ceiling() -> int:
        return anyio.to_thread.current_default_thread_limiter().total_tokens

    pool = make_engine(tmp_path).pool
    assert isinstance(pool, QueuePool)
    assert pool.size() + pool._max_overflow >= anyio.run(anyio_ceiling)


def test_the_address_merge_keeps_links_that_were_already_handed_out(tmp_path, monkeypatch):
    """The data half of the one-address migration, on a database that predates it: an event whose name
    had taken over the link must still answer to the random link that came before it, and aliases must
    survive. Links people already hold are the thing this migration could lose."""
    merge = dbmod.MIGRATIONS_DIR / "20261004200000_one_address.sql"
    earlier = tmp_path / "earlier"
    earlier.mkdir()
    for f in dbmod.MIGRATIONS_DIR.glob("*.sql"):
        if f != merge:
            (earlier / f.name).write_bytes(f.read_bytes())

    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", earlier)  # the schema before the merge
    data_dir = tmp_path / "hub"
    dbmod.migrate(data_dir)
    with dbmod.make_engine(data_dir).begin() as conn:
        conn.execute(
            text(
                "INSERT INTO events (name, date, folder, share_token, slug, slug_aliases, visibility) VALUES "
                "('Named', '2026-10-02', '/photos/named', 'RaNd0m-ToKen', 'named-2026', ',old-one,', 'link'),"
                "('Bare', '2026-10-03', '/photos/bare', 'An0ther-ToKen', NULL, '', 'link')"
            )
        )

    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", merge.parent)  # now the merge itself
    dbmod.migrate(data_dir)
    with dbmod.make_engine(data_dir).connect() as conn:
        # share_token is the column the address lives in (the model maps it to `address`)
        rows = dict(conn.execute(text("SELECT name, share_token || '|' || aliases FROM events")).all())
    assert rows["Named"] == "named-2026|RaNd0m-ToKen,old-one"
    assert rows["Bare"] == "An0ther-ToKen|"


def test_the_relative_paths_migration_strips_a_nested_volume(tmp_path):
    from datetime import date as day

    from sqlalchemy.orm import Session

    from pics.hub.events.models import Event
    from pics.hub.photos.models import FileState, Photo, PhotoFile

    migrate(tmp_path)
    engine = make_engine(tmp_path)
    with Session(engine) as db:
        db.add(Event(id=1, name="Game", date=day(2026, 10, 3), folder="/apps/pics/photos/2026-10-03 Game"))
        db.add(Event(id=2, name="Canary", date=day(2026, 10, 3), folder="/apps/pics/photos/.canary"))
        db.add(
            Photo(
                id=1,
                event_id=1,
                stem="A",
                camera="",
                serial="",
                camera_rating=0,
                rating=0,
                exposure="",
                mean_luma=0,
                sharpness=0,
                dhash=0,
            )
        )
        db.add(
            PhotoFile(
                id=7,
                photo_id=1,
                kind="jpeg",
                name="A.JPG",
                size=1,
                sha256="s1",
                state=FileState.present,
                path="/apps/pics/photos/2026-10-03 Game/A.JPG",
            )
        )
        db.add(
            PhotoFile(
                id=8,
                photo_id=1,
                kind="raw",
                name="A.NEF",
                size=1,
                sha256="s2",
                state=FileState.trashed,
                path="/apps/pics/photos/2026-10-03 Game/A.NEF",
                trash_path="/apps/pics/trash/2026-10-03 Game/8-A.NEF",
            )
        )
        db.commit()
    sql = next(MIGRATIONS.glob("*_relative_paths.sql")).read_text().split("-- migrate:down")[0]
    with engine.begin() as conn:
        conn.connection.executescript(sql)
    with Session(engine) as db:
        assert {e.folder for e in db.query(Event)} == {"2026-10-03 Game", ".canary"}
        assert db.get(PhotoFile, 7).path == "2026-10-03 Game/A.JPG"
        assert db.get(PhotoFile, 8).path == "2026-10-03 Game/A.NEF"
        assert db.get(PhotoFile, 8).trash_path == "2026-10-03 Game/8-A.NEF"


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


def test_the_purged_files_migration_turns_fully_deleted_photos_into_hashes(tmp_path, monkeypatch):
    """The data half of the migration, on a database that predates it: a photo whose every file was purged goes with
    what hangs off it, a photo with a file left stays, and the hashes of the first are kept."""
    this = dbmod.MIGRATIONS_DIR / "20261119120000_purged_files.sql"
    earlier = tmp_path / "earlier"
    earlier.mkdir()
    for f in dbmod.MIGRATIONS_DIR.glob("*.sql"):
        if f != this:
            (earlier / f.name).write_bytes(f.read_bytes())
    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", earlier)
    data_dir = tmp_path / "hub"
    dbmod.migrate(data_dir)
    engine = dbmod.make_engine(data_dir)
    photo = (
        "INSERT INTO photos (id, event_id, stem, camera, serial, camera_rating, rating, exposure, mean_luma, sharpness, dhash) "
        "VALUES ({id}, 1, 'S{id}', 'C', '1', 0, 0, 'ok', 1, 1, 0)"
    )
    file = "INSERT INTO photo_files (photo_id, kind, name, size, sha256, state) VALUES ({id}, '{kind}', 'f', 1, '{sha}', '{state}')"
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO events (id, name, date, folder, share_token, visibility) VALUES (1, 'E', '2026-10-02', '/photos/e', 'tok', 'link')"))
        for pid, files in {1: [("jpeg", "a", "deleted"), ("raw", "b", "deleted")], 2: [("jpeg", "c", "deleted"), ("raw", "d", "trashed")]}.items():
            conn.execute(text(photo.format(id=pid)))
            for kind, sha, state in files:
                conn.execute(text(file.format(id=pid, kind=kind, sha=sha, state=state)))
        conn.execute(text("INSERT INTO photo_numbers (photo_id, number) VALUES (1, '7'), (2, '8')"))
        conn.execute(text("INSERT INTO stats (event_id, photo_id, day, kind, label, count) VALUES (1, 1, '2026-10-02', 'view', '', 4), (1, 2, '2026-10-02', 'view', '', 5)"))
        conn.execute(text("UPDATE events SET cover_photo_id = 1"))

    monkeypatch.setattr(dbmod, "MIGRATIONS_DIR", this.parent)
    dbmod.migrate(data_dir)
    with engine.connect() as conn:
        one = lambda sql: conn.execute(text(sql)).scalars().all()  # noqa: E731
        assert one("SELECT id FROM photos") == [2]
        assert sorted(one("SELECT sha256 FROM purged_files")) == ["a", "b"]
        assert one("SELECT photo_id FROM photo_numbers") == [2]
        assert one("SELECT photo_id FROM stats") == [2]
        assert one("SELECT cover_photo_id FROM events") == [None]
