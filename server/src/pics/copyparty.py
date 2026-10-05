"""Thin client for the copyparty HTTP API: the only code that touches photos on the NAS.

On the photos volume the service account has rwm but no d. Copyparty then refuses deletes, renames
instead of overwriting on upload, and refuses to move onto an existing file. Only the separate trash
volume allows delete, and `delete()` refuses any other path too. See docs/storage.md.
"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote, unquote, urlparse

import httpx

from pics.config import CopypartySettings
from pics.net import first_reachable


class CopypartyError(Exception):
    pass


@dataclass
class Upload:
    path: str  # where copyparty actually stored it; differs from the request on a name clash
    sha512_prefix: str


def join(*parts: str) -> str:
    return "/" + "/".join(p.strip("/") for p in parts if p.strip("/"))


def sha512_prefix(f: BinaryIO) -> str:
    # copyparty returns the first 56 hex chars of the sha512
    h = hashlib.sha512()
    for chunk in iter(lambda: f.read(1 << 20), b""):
        h.update(chunk)
    return h.hexdigest()[:56]


class Copyparty:
    def __init__(self, settings: CopypartySettings, timeout: float = 120):
        self.root = settings.root
        self.trash_root = settings.trash_root
        self.url = first_reachable(settings.url.split())
        self._http = httpx.Client(base_url=self.url, headers={"PW": settings.password}, timeout=timeout)

    def _url(self, path: str) -> str:
        return quote(path)

    def list_files(self, folder: str) -> list[dict]:
        """Files directly in `folder`, each with `name`, `size` and unix `ts` (mtime). Missing folder: empty list."""
        r = self._http.get(self._url(folder) + "/", params={"ls": ""})
        if r.status_code == 404:
            return []
        self._check(r)
        return [{"name": unquote(f["href"]), "size": f["sz"], "ts": f.get("ts", 0)} for f in r.json()["files"]]

    def exists(self, path: str) -> bool:
        folder, _, name = path.rpartition("/")
        return any(f["name"] == name for f in self.list_files(folder))

    def walk(self, folder: str, depth: int = 6) -> Iterator[tuple[str, int]]:
        """(path, size) of every file under `folder`, `depth` folder levels deep. The copyparty ls
        answers with `dirs` (each `href` ends in /) and `files`, so recursion needs both."""
        r = self._http.get(self._url(folder) + "/", params={"ls": ""})
        if r.status_code == 404:
            return
        self._check(r)
        body = r.json()
        for f in body.get("files", ()):
            yield join(folder, unquote(f["href"])), f["sz"]
        for d in body.get("dirs", ()) if depth > 0 else ():
            yield from self.walk(join(folder, unquote(d["href"]).rstrip("/")), depth - 1)

    def sha512_of(self, path: str) -> str:
        """sha512 prefix of a file already on the NAS, to compare with `sha512_prefix`."""
        with self.stream(path) as r:
            h = hashlib.sha512()
            for chunk in r.iter_bytes(1 << 20):
                h.update(chunk)
        return h.hexdigest()[:56]

    def can_list(self, folder: str) -> bool:
        """Whether this account may see `folder`. Copyparty hides what it may not see, so a wrong password looks like a missing folder."""
        return self._http.get(self._url(folder) + "/", params={"ls": ""}).status_code == 200

    def upload(self, local: Path, dest_path: str) -> Upload:
        with local.open("rb") as f:
            r = self._http.put(self._url(dest_path), params={"j": ""}, content=f)
        self._check(r)
        body = r.json()
        return Upload(path=unquote(urlparse(body["fileurl"]).path), sha512_prefix=body["sha512"])

    @contextmanager
    def stream(self, path: str) -> Iterator[httpx.Response]:
        with self._http.stream("GET", self._url(path)) as r:
            self._check(r)
            yield r

    def read(self, path: str) -> bytes:
        r = self._http.get(self._url(path))
        self._check(r)
        return r.content

    def move(self, src: str, dest: str) -> None:
        """Move a file. Creates missing folders. Fails if `dest` exists."""
        r = self._http.post(self._url(src), params={"move": dest})
        self._check(r)

    def delete(self, path: str) -> None:
        """Delete a file from the trash volume. Anything else is refused here, before copyparty refuses it too."""
        if not path.startswith(self.trash_root.rstrip("/") + "/"):
            raise CopypartyError(f"refusing to delete outside the trash volume: {path}")
        r = self._http.post(self._url(path), params={"delete": ""})
        if r.status_code in (400, 404) and "not found" in r.text:
            return  # already gone, e.g. deleted by hand in copyparty: the goal is met (copyparty answers 400)
        self._check(r)

    def _check(self, r: httpx.Response) -> None:
        if r.is_success:
            return
        detail = r.read().decode(errors="replace").strip()[:200]
        raise CopypartyError(f"{r.request.method} {r.request.url.path}: {r.status_code} {detail}")

    def close(self) -> None:
        self._http.close()
