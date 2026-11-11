"""The copyparty backend: a thin client for its HTTP API.

On the photos volume the service account has rwm but no d. Copyparty then refuses deletes, renames
instead of overwriting on upload, and refuses to move onto an existing file. Only the separate trash
volume allows delete. See docs/storage.md.
"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import httpx

from pics.config import CopypartySettings
from pics.net import Unreachable, first_reachable
from pics.storage.base import Checksum, Storage, StorageError, StoredFile, Upload, join

CHUNK = 1 << 20


class CopypartyError(StorageError):
    pass


class _Sha512Prefix:
    """Copyparty reports the first 56 hex characters of the sha512."""

    def __init__(self):
        self._h = hashlib.sha512()

    def update(self, data: bytes, /) -> None:
        self._h.update(data)

    def hexdigest(self) -> str:
        return self._h.hexdigest()[:56]


@contextmanager
def _transport():
    """A dead link or NAS is a StorageError like any other, so callers don't need to know the HTTP library."""
    try:
        yield
    except httpx.TransportError as e:
        raise CopypartyError(f"can't reach copyparty: {e}") from e


class Copyparty(Storage):
    def __init__(self, settings: CopypartySettings, mount: Path | None = None, timeout: float = 120, strict: bool = False):
        """`strict`: raise CopypartyError if no URL answers, instead of keeping the last one (the hub
        must start with the NAS down; an import must not)."""
        super().__init__(settings.root, settings.trash_root, mount)
        try:
            self.url = first_reachable(settings.url.split(), strict=strict)
        except Unreachable as e:
            raise CopypartyError(f"can't reach copyparty at any of: {e}") from e
        self._http = httpx.Client(base_url=self.url, headers={"PW": settings.password}, timeout=timeout)

    def new_checksum(self) -> Checksum:
        return _Sha512Prefix()

    def _ls(self, folder: str) -> httpx.Response:
        with _transport():
            return self._http.get(quote(folder) + "/", params={"ls": ""})

    def list_files(self, folder: str) -> list[StoredFile]:
        r = self._ls(folder)
        if r.status_code == 404:
            return []
        self._check(r)
        return [StoredFile(unquote(f["href"]), f["sz"], f.get("ts", 0)) for f in r.json()["files"]]

    def walk(self, folder: str, depth: int = 6) -> Iterator[tuple[str, int]]:
        """Copyparty's ls answers with `dirs` (each `href` ends in /) and `files`, so recursion needs both."""
        r = self._ls(folder)
        if r.status_code == 404:
            return
        self._check(r)
        body = r.json()
        for f in body.get("files", ()):
            yield join(folder, unquote(f["href"])), f["sz"]
        if depth > 0:
            for d in body.get("dirs", ()):
                yield from self.walk(join(folder, unquote(d["href"]).rstrip("/")), depth - 1)

    def can_list(self, folder: str) -> bool:
        """Copyparty hides what an account may not see, so a wrong password looks like a missing folder."""
        return self._ls(folder).status_code == 200

    def upload(self, local: Path, dest_path: str) -> Upload:
        with local.open("rb") as f, _transport():
            r = self._http.put(quote(dest_path), params={"j": ""}, content=f)
        self._check(r)
        body = r.json()
        return Upload(path=unquote(urlparse(body["fileurl"]).path), checksum=body["sha512"])

    @contextmanager
    def stream(self, path: str) -> Iterator[Iterator[bytes]]:
        with _transport(), self._http.stream("GET", quote(path)) as r:
            self._check(r)
            yield r.iter_bytes(CHUNK)

    def move(self, src: str, dest: str) -> None:
        """Between two filesystems copyparty copies, and a full disk (a 5xx) leaves a truncated `dest` with `src`
        intact, so every retry would be refused as "destination exists". Remove it where this account may delete
        (the trash volume); elsewhere say where it is. A refusal (4xx) or a `dest` that isn't smaller than `src`
        is never touched, so a file that was already there can't be deleted by this."""
        with _transport():
            r = self._http.post(quote(src), params={"move": dest})
        if r.status_code >= 500 and self._is_truncated_copy(src, dest):
            try:
                self.delete(dest)
            except StorageError as e:
                raise CopypartyError(
                    f"the move failed ({r.status_code}) and left a partial file at {dest} that couldn't be removed "
                    f"({e}): remove it in copyparty, then try again"
                ) from e
            raise CopypartyError(f"the move failed ({r.status_code}), likely a full disk; the partial copy was removed, so it is safe to try again")
        self._check(r)

    def _is_truncated_copy(self, src: str, dest: str) -> bool:
        try:
            src_size, dest_size = self.size(src), self.size(dest)
        except CopypartyError:
            return False  # can't look: the move's own error is the one to report
        return src_size is not None and dest_size is not None and dest_size < src_size

    def _delete(self, path: str) -> None:
        with _transport():
            r = self._http.post(quote(path), params={"delete": ""})
        if r.status_code in (400, 404) and "not found" in r.text:
            return  # already gone, e.g. deleted by hand in copyparty: the goal is met (copyparty answers 400)
        self._check(r)

    def _check(self, r: httpx.Response) -> None:
        if r.is_success:
            return
        detail = r.read().decode(errors="replace").strip()[:200]
        if detail.startswith("<"):
            detail = ""  # copyparty's error pages are HTML; the status says it
        raise CopypartyError(f"{r.request.method} {r.request.url.path}: {r.status_code} {detail}".strip())
