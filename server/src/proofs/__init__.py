"""Command line entry point: `proofs hub`, `proofs importer`, `proofs gen`, `proofs snapshot-db`."""

import argparse
import sqlite3
import sys
import webbrowser
from pathlib import Path

from platformdirs import user_data_dir

from proofs.config import APP_NAME, ENV_FILE

GENERATED = {
    "config": Path(__file__).resolve().parents[3] / "docs" / "config.md",
    "hub": Path(__file__).resolve().parents[3] / "web" / "openapi" / "hub.json",
    "importer": Path(__file__).resolve().parents[3] / "web" / "openapi" / "importer.json",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        prog=APP_NAME, description=f"Settings are read from the environment and {ENV_FILE}"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hub", help="run the hub: database, cull UI and public share pages")
    sub.add_parser("importer", help="run the import page on this machine and open it in a browser")
    gen = sub.add_parser("gen", help="regenerate docs/config.md and the OpenAPI schemas the web app is typed from")
    gen.add_argument("--check", action="store_true", help="fail if anything generated is out of date")
    snap = sub.add_parser("snapshot-db", help="write a consistent copy of the hub database, for backups")
    snap.add_argument("dest", type=Path)
    args = parser.parse_args()

    if args.command == "hub":
        _run_hub()
    elif args.command == "importer":
        _run_importer()
    elif args.command == "gen":
        sys.exit(_gen(check=args.check))
    elif args.command == "snapshot-db":
        _snapshot_db(args.dest)


def _run_hub() -> None:
    import uvicorn

    from proofs.config import copyparty_settings, hub_settings
    from proofs.hub.app import create_app
    from proofs.web import ensure_built

    ensure_built()
    settings = hub_settings()
    uvicorn.run(
        create_app(settings, copyparty_settings()),
        host=settings.host,
        port=settings.port,
        # Never trust X-Forwarded-For: it can be forged to look like a LAN address. See hub/security/guards.py.
        proxy_headers=False,
    )


def _run_importer() -> None:
    import uvicorn

    from proofs.config import copyparty_settings, importer_settings
    from proofs.importer.app import create_app
    from proofs.web import ensure_built

    ensure_built()
    settings = importer_settings()
    url = f"http://127.0.0.1:{settings.port}/import"
    print(f"Import page: {url}")
    webbrowser.open(url)
    models_dir = Path(user_data_dir(APP_NAME)) / "models"
    uvicorn.run(create_app(settings, copyparty_settings(), models_dir), host="127.0.0.1", port=settings.port)


def _gen(check: bool) -> int:
    from proofs.gen import render_config_doc, render_openapi

    outputs = {"config": render_config_doc(), **render_openapi()}
    stale = [
        name for name, text in outputs.items() if not GENERATED[name].exists() or GENERATED[name].read_text() != text
    ]
    if check:
        for name in stale:
            print(f"{GENERATED[name]} is out of date: run `uv run proofs gen`", file=sys.stderr)
        return 1 if stale else 0
    for name in stale:
        GENERATED[name].parent.mkdir(parents=True, exist_ok=True)
        GENERATED[name].write_text(outputs[name])
        print(f"wrote {GENERATED[name]}")
    return 0


def _snapshot_db(dest: Path) -> None:
    from proofs.config import hub_settings

    # sqlite's backup API copies a consistent snapshot even while the hub is writing
    src = sqlite3.connect(hub_settings().data_dir / "proofs.db")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(dest) as out:
        src.backup(out)
    src.close()
    print(f"wrote {dest}")
