"""Serve the built SvelteKit app (web/build) from FastAPI, building it first if it's missing or stale."""

import shutil
import subprocess
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

WEB_DIR = Path(__file__).resolve().parents[3] / "web"
BUILD_DIR = WEB_DIR / "build"


def ensure_built() -> None:
    """In a source checkout, rebuild when a source, static file, API schema or config file is newer than the build.

    The Docker image ships a prebuilt web/build and no web/src, so this is a no-op there.
    """
    src = WEB_DIR / "src"
    if not src.exists():
        return
    index = BUILD_DIR / "index.html"
    built_at = index.stat().st_mtime if index.exists() else 0
    inputs = [p for folder in ("src", "static", "openapi") for p in (WEB_DIR / folder).rglob("*")]
    inputs += WEB_DIR.glob("[!.]*")  # package.json, bun.lock, vite.config.ts, ...
    if built_at and all(p.stat().st_mtime <= built_at for p in inputs if p.is_file()):
        return
    bun = shutil.which("bun")
    if not bun:
        raise SystemExit("The web app needs building and bun isn't installed: https://bun.sh, then rerun.")
    print("Building the web app (only after it changes)...")
    subprocess.run([bun, "install"], cwd=WEB_DIR, check=True)
    subprocess.run([bun, "run", "build"], cwd=WEB_DIR, check=True)


def mount_spa(app: FastAPI, public: bool = False) -> None:
    """Static files by path; any other non-API path gets index.html so client-side routes work.

    `public`: the guest surface has no login and no importer — those pages redirect home, so a
    stranger on the tunnel can never even see a login form.
    """

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        if public and path.split("/")[0] in ("login", "import"):
            return RedirectResponse("/")
        if not (BUILD_DIR / "index.html").exists():
            raise HTTPException(503, "The web app isn't built yet: run `bun run build` in web/.")
        file = (BUILD_DIR / path).resolve()
        if path and file.is_file() and file.is_relative_to(BUILD_DIR):
            return FileResponse(file)
        return FileResponse(BUILD_DIR / "index.html")
