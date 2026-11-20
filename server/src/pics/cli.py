"""The `pics` command line: one subparser per command, each naming the function that runs it."""

import argparse
import sys
import webbrowser
from pathlib import Path

from pics.config import APP_NAME, CONFIG_FILE, create_config_file, models_dir, warn_if_config_is_readable_by_others


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog=APP_NAME, description=f"Settings are read from the environment and {CONFIG_FILE}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, run, help: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help)
        p.set_defaults(func=run)
        return p

    command("config", _config, "create the settings file (if there is none) and print where it is")
    command(
        "check",
        _check,
        "show where the importer's settings come from and whether the hub and copyparty accept them",
    )
    command("hub", _run_hub, "run the hub: database, cull UI and public share pages")
    command("importer", _run_importer, "run the import page on this machine and open it in a browser")
    gen = command("gen", _gen, "regenerate docs/config.md and the OpenAPI schemas the web app is typed from")
    gen.add_argument("--check", action="store_true", help="fail if anything generated is out of date")
    command(
        "reindex", _reindex, "rebuild events from the folders in IMPORTER_NAS_MOUNT, e.g. after losing the database"
    )
    reanalyze = command(
        "reanalyze",
        _reanalyze,
        "register photos added to an event's folder by hand, and measure known photos again (--stem, --all)",
    )
    reanalyze.add_argument("event", help="the event's id or its exact name")
    reanalyze.add_argument("--stem", action="append", help="also measure this known photo again, e.g. DSC_0001 (repeatable)")
    reanalyze.add_argument("--all", action="store_true", help="measure every known photo again, not just pick up new files")
    reanalyze.add_argument("--reimport", action="store_true", help="also register files in the folder that were deleted from the trash before")
    snap = command("snapshot-db", _snapshot_db, "write a consistent copy of the hub database, for backups")
    snap.add_argument("dest", type=Path)
    verify = command(
        "verify",
        _verify,
        "read the hidden ownership mark out of photo files, e.g. one re-uploaded to social media",
    )
    verify.add_argument("images", nargs="+", type=Path)

    args = parser.parse_args(argv)
    warn_if_config_is_readable_by_others()
    args.func(args)


def _settings(*loaders):
    """Each settings object, or a one-line exit naming what is missing instead of a pydantic traceback."""
    from pydantic import ValidationError

    try:
        return [load() for load in loaders]
    except ValidationError as e:
        # Model-level errors have no field location; their own message is the whole answer.
        problems = [
            (".".join(str(p) for p in err["loc"]) or err["msg"].removeprefix("Value error, ")).rstrip(".")
            for err in e.errors()
        ]
        raise SystemExit(
            f"Missing or invalid settings: {', '.join(problems)}. Run `pics config` to find the settings file."
        ) from None


def _check(args: argparse.Namespace) -> None:
    from pics.check import run_check
    from pics.config import copyparty_settings, importer_settings

    print("\n".join(run_check(*_settings(importer_settings, copyparty_settings))))


def _config(args: argparse.Namespace) -> None:
    made = create_config_file()
    print(f"{'Created' if made else 'Already there'}: {CONFIG_FILE}")
    print("Edit it with any text editor; the settings are listed in docs/config.md.")


def _run_hub(args: argparse.Namespace) -> None:
    import threading

    import uvicorn

    from pics.config import copyparty_settings, hub_settings
    from pics.hub.app import create_app, create_guest_app
    from pics.web import ensure_built

    ensure_built()
    settings, copyparty = _settings(hub_settings, copyparty_settings)
    app = create_app(settings, copyparty)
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


def _run_importer(args: argparse.Namespace) -> None:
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


def _strict_clients(settings, copyparty):
    """The hub client and storage for a command run by hand. Strict: an unreachable hub or NAS stops the command with a message, not once per file."""
    from pics.importer.hub_client import HubClient, HubError
    from pics.storage import StorageError, open_storage

    try:
        return (
            HubClient(settings.hub_url, settings.hub_password, strict=True),
            open_storage(copyparty, settings.nas_mount, strict=True),
        )
    except (HubError, StorageError) as e:
        raise SystemExit(str(e)) from None


def _reindex(args: argparse.Namespace) -> None:
    from pics.config import copyparty_settings, importer_settings
    from pics.importer.reindex import reindex

    settings, copyparty = _settings(importer_settings, copyparty_settings)
    if not settings.nas_mount:
        raise SystemExit("Set IMPORTER_NAS_MOUNT to where the photos volume is mounted.")
    hub, storage = _strict_clients(settings, copyparty)
    reindex(settings.nas_mount, hub, storage, models_dir())


def _pick_event(hub, text: str) -> dict:
    """The one event whose id or exact name is `text`, or exit listing the events there are."""
    events = hub.events()
    matches = [e for e in events if str(e["id"]) == text or e["name"] == text]
    if len(matches) != 1:
        known = ", ".join(f"{e['id']}: {e['name']}" for e in events) or "none yet"
        raise SystemExit(f"{'No' if not matches else 'More than one'} event matches '{text}'. Events: {known}")
    return matches[0]


def _reanalyze(args: argparse.Namespace) -> None:
    from pics.config import copyparty_settings, importer_settings
    from pics.importer.hub_client import HubError
    from pics.importer.reanalyze import reanalyze
    from pics.storage import StorageError

    settings, copyparty = _settings(importer_settings, copyparty_settings)
    hub, storage = _strict_clients(settings, copyparty)
    try:
        event = _pick_event(hub, args.event)
        result = reanalyze(event["id"], hub, storage, models_dir(), set(args.stem or ()), args.all, args.reimport)
    except (HubError, StorageError) as e:
        raise SystemExit(str(e)) from None
    if not (result.registered or result.done or result.errors or result.unregistered or result.previously_deleted):
        print("Nothing new. --all measures every photo again; --stem NAME measures one.")
    else:
        print(f"{result.registered} new photos registered, {result.done} measured again, {len(result.errors)} errors")
    for path in result.unregistered:
        print(f"  not registered, the hub has this file under another path (delete it if it's a copy) or it was deleted before: {path}")
    if result.previously_deleted:
        print(
            f"  {result.previously_deleted} of these were deleted from the trash before, so the hub skips them. To bring them back, run again with --reimport"
        )
    for stem in result.unknown_stems:
        print(f"  no photo named {stem} in this event")
    for error in result.errors:
        print(f"  {error}")
    if result.errors:
        raise SystemExit(1)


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


def _snapshot_db(args: argparse.Namespace) -> None:
    from pics.hub.backup import snapshot

    snapshot(_existing_hub_data_dir(), args.dest)
    print(f"wrote {args.dest}")


def _gen(args: argparse.Namespace) -> None:
    from pics.gen import generate

    sys.exit(generate(check=args.check))


def _verify(args: argparse.Namespace) -> None:
    from pics.config import hub_settings
    from pics.hub.share.verify import verify

    _existing_hub_data_dir()
    verify(args.images, hub_settings())
