"""Rebuild the hub's database from the folders on the NAS, after the database was lost.

The folders are the truth for what exists; the database only adds caches and access state. So every
photo comes back undecided and unshared: losing the database can make photos private, never public.
"""

import re
from datetime import date
from pathlib import Path

from pics.analysis.files import find_pairs
from pics.copyparty import Copyparty, join
from pics.importer.hub_client import HubClient
from pics.importer.pipeline import Status, run_import

FOLDER = re.compile(r"^(\d{4}-\d{2}-\d{2}) (.+)$")  # "2026-10-03 Championship game", as the hub names them


def reindex(mount: Path, hub: HubClient, copyparty: Copyparty, models_dir: Path) -> None:
    known = {e["folder"] for e in hub.events()}
    for folder in sorted(p for p in mount.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        if join(copyparty.root, folder.name) in known:
            print(f"skip {folder.name}: already an event")
            continue
        if not find_pairs(folder):
            print(f"skip {folder.name}: no photos in it (an emptied gallery's folder remnant, most likely)")
            continue
        m = FOLDER.match(folder.name)
        event_date, name = (date.fromisoformat(m[1]), m[2]) if m else (date.today(), folder.name)
        event = hub.create_event(name, event_date.isoformat(), folder=folder.name)
        status = Status()
        run_import(folder, event["id"], hub, copyparty, models_dir, status, nas_mount=mount)
        print(f"{folder.name}: {status.analyzed} photos, {status.skipped} already known, {len(status.errors)} errors")
        for error in status.errors:
            print(f"  {error}")
