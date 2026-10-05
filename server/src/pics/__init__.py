"""Command line entry point. `pics --help` lists the commands."""

import argparse
import sys
import webbrowser
from pathlib import Path

from sqlalchemy.orm import Session

from pics.config import APP_NAME, CONFIG_FILE, create_config_file, models_dir, warn_if_config_is_readable_by_others


def main() -> None:
    parser = argparse.ArgumentParser(
        prog=APP_NAME, description=f"Settings are read from the environment and {CONFIG_FILE}"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("config", help="create the settings file (if there is none) and print where it is")
    sub.add_parser(
        "check", help="show where the importer's settings come from and whether the hub and copyparty accept them"
    )
    sub.add_parser("hub", help="run the hub: database, cull UI and public share pages")
    sub.add_parser("importer", help="run the import page on this machine and open it in a browser")
    gen = sub.add_parser("gen", help="regenerate docs/config.md and the OpenAPI schemas the web app is typed from")
    gen.add_argument("--check", action="store_true", help="fail if anything generated is out of date")
    sub.add_parser(
        "reindex", help="rebuild events from the folders in IMPORTER_NAS_MOUNT, e.g. after losing the database"
    )
    snap = sub.add_parser("snapshot-db", help="write a consistent copy of the hub database, for backups")
    snap.add_argument("dest", type=Path)
    verify = sub.add_parser(
        "verify",
        help="read the hidden ownership mark out of photo files, e.g. one re-uploaded to social media",
    )
    verify.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    warn_if_config_is_readable_by_others()

    if args.command == "check":
        _check()
    elif args.command == "config":
        _config()
    elif args.command == "hub":
        _run_hub()
    elif args.command == "importer":
        _run_importer()
    elif args.command == "gen":
        sys.exit(_gen(check=args.check))
    elif args.command == "reindex":
        _reindex()
    elif args.command == "snapshot-db":
        _snapshot_db(args.dest)
    elif args.command == "verify":
        _verify(args.images)


def _check() -> None:
    from pydantic import ValidationError

    from pics.check import run_check
    from pics.config import copyparty_settings, importer_settings

    try:
        lines = run_check(importer_settings(), copyparty_settings())
    except ValidationError as e:
        missing = ", ".join(".".join(str(p) for p in err["loc"]) for err in e.errors())
        raise SystemExit(
            f"Missing or invalid settings: {missing}. Run `pics config` to find the settings file."
        ) from None
    print("\n".join(lines))


def _config() -> None:
    made = create_config_file()
    print(f"{'Created' if made else 'Already there'}: {CONFIG_FILE}")
    print("Edit it with any text editor; the settings are listed in docs/config.md.")


def _run_hub() -> None:
    import threading

    import uvicorn

    from pics.config import copyparty_settings, hub_settings
    from pics.hub.app import create_app, create_guest_app
    from pics.web import ensure_built

    ensure_built()
    settings = hub_settings()
    app = create_app(settings, copyparty_settings())
    # The guest surface runs alongside on its own port: point a tunnel there and no proxy path rules
    # are needed — it has no owner routes to protect.
    guest = uvicorn.Server(
        uvicorn.Config(
            create_guest_app(app),
            host=settings.host,
            port=settings.public_port,
            # Never trust X-Forwarded-For: it can be forged. See hub/security/guards.py.
            proxy_headers=False,
            log_level="warning",
        )
    )
    threading.Thread(target=guest.run, daemon=True).start()
    uvicorn.run(app, host=settings.host, port=settings.port, proxy_headers=False)


def _run_importer() -> None:
    import uvicorn

    from pics.config import copyparty_settings, importer_settings
    from pics.importer.app import create_app
    from pics.web import ensure_built

    ensure_built()
    settings = importer_settings()
    url = f"http://127.0.0.1:{settings.port}/import"
    print(f"Import page: {url}")
    webbrowser.open(url)
    uvicorn.run(create_app(settings, copyparty_settings(), models_dir()), host="127.0.0.1", port=settings.port)


def _reindex() -> None:
    from pics.config import copyparty_settings, importer_settings
    from pics.importer.hub_client import HubClient
    from pics.importer.reindex import reindex
    from pics.storage import open_storage

    settings = importer_settings()
    if not settings.nas_mount:
        raise SystemExit("Set IMPORTER_NAS_MOUNT to where the photos volume is mounted.")
    hub = HubClient(settings.hub_url, settings.hub_password)
    reindex(settings.nas_mount, hub, open_storage(copyparty_settings(), settings.nas_mount), models_dir())


def _gen(check: bool) -> int:
    from pics.gen import GENERATED, render_config_doc, render_openapi

    outputs = {"config": render_config_doc(), **render_openapi()}
    stale = [
        name for name, text in outputs.items() if not GENERATED[name].exists() or GENERATED[name].read_text() != text
    ]
    if check:
        for name in stale:
            print(f"{GENERATED[name]} is out of date: run `uv run pics gen`", file=sys.stderr)
        return 1 if stale else 0
    for name in stale:
        GENERATED[name].parent.mkdir(parents=True, exist_ok=True)
        GENERATED[name].write_text(outputs[name])
        print(f"wrote {GENERATED[name]}")
    return 0


def _existing_hub_data_dir() -> Path:
    """The hub's data dir, or exit: opening a missing database would create an empty one and look like success."""
    from pics.config import hub_settings
    from pics.hub.db import db_path

    data_dir = hub_settings().data_dir
    if not db_path(data_dir).exists():
        raise SystemExit(
            f"no database at {db_path(data_dir)}: run `pics hub` once, or set HUB_DATA_DIR to the hub's data folder"
        )
    return data_dir


def _snapshot_db(dest: Path) -> None:
    from pics.hub.backup import snapshot

    snapshot(_existing_hub_data_dir(), dest)
    print(f"wrote {dest}")


def _verify(paths: list[Path]) -> None:
    """For each file: does it carry an event's hidden mark? The payloads come from the events table."""
    from sqlalchemy import select

    from pics.hub import models as hub_models  # every model, so the mapper registry resolves
    from pics.hub.db import make_engine
    from pics.hub.share import hidden

    with Session(make_engine(_existing_hub_data_dir())) as db:
        events = db.scalars(select(hub_models.Event)).all()
    expected = [
        (hidden.payload_for(e.id, e.folder), f"{e.name} — event {e.id}, folder {e.folder}, {e.date}") for e in events
    ]
    for path in paths:
        jpeg = path.read_bytes()
        found = hidden.match(jpeg, expected)
        if found:
            label, size, wrong = found
            print(f"{path}: YES — {label} (read at {size}, {wrong} flipped bits)")
        else:
            print(f"{path}: no readable mark (screenshot, crop, heavy edit, or an unknown event)")
