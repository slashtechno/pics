"""The importer's only way to reach the hub: its HTTP API, with the owner password as a bearer token."""

import httpx

from pics.hub.ingest.schemas import (
    Analysis,
    FileIn,
    KnownFile,
    KnownIn,
    PhotoIn,
    PresentPhoto,
    Registered,
    RegisteredFile,
    UploadedIn,
)
from pics.net import Unreachable, first_reachable


class AlreadyImported(Exception):
    """The hub has this file already, e.g. another import got there first."""


class HubError(RuntimeError):
    """The hub said no, in words fit to show the person at the import page."""


HUB_TIMEOUT_SECONDS = 60  # generous: registering a photo uploads two previews, possibly over a slow link
KNOWN_BATCH = 500  # hashes per /ingest/known call, to keep each request body small


class HubClient:
    def __init__(self, url: str, password: str, strict: bool = False):
        """`strict`: raise HubError if no URL answers, instead of keeping the last one."""
        try:
            self.url = first_reachable(url.split(), strict=strict)
        except Unreachable as e:
            raise HubError(f"can't reach the hub at any of: {e}") from e
        # Bytes, because httpx encodes a str header as ASCII and the password may hold any character
        auth = {"Authorization": f"Bearer {password}".encode()}
        self._http = httpx.Client(base_url=self.url + "/api", headers=auth, timeout=HUB_TIMEOUT_SECONDS)

    def _send(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            return self._http.request(method, path, **kwargs)
        except httpx.TransportError as e:
            raise HubError(f"can't reach the hub at {self.url}: {e}") from e

    def _ok(self, r: httpx.Response) -> httpx.Response:
        if r.status_code == 401:
            raise HubError(
                f"The hub at {self.url} rejected the password. hub_password in the importer's settings must be "
                "the same as the hub's login password."
            )
        if r.is_error:
            raise HubError(f"hub: {r.request.method} {r.request.url.path} {r.status_code} {r.text[:200]}")
        return r

    def events(self, include_deleted: bool = False) -> list[dict]:
        return self._ok(self._send("GET", "/events", params={"include_deleted": include_deleted})).json()

    def event(self, event_id: int) -> dict:
        return self._ok(self._send("GET", f"/events/{event_id}")).json()

    def create_event(self, name: str, date: str, folder: str | None = None) -> dict:
        return self._ok(self._send("POST", "/events", json={"name": name, "date": date, "folder": folder})).json()

    def known(self, hashes: list[str]) -> dict[str, KnownFile]:
        known: dict[str, KnownFile] = {}
        for i in range(0, len(hashes), KNOWN_BATCH):
            body = KnownIn(sha256=hashes[i : i + KNOWN_BATCH]).model_dump()
            for row in self._ok(self._send("POST", "/ingest/known", json=body)).json():
                known[row["sha256"]] = KnownFile.model_validate(row)
        return known

    def register(self, photo: PhotoIn, thumb: bytes, large: bytes) -> Registered:
        r = self._send(
            "POST",
            "/ingest/photos",
            data={"meta": photo.model_dump_json()},
            files={"thumb": ("thumb.jpg", thumb, "image/jpeg"), "large": ("large.jpg", large, "image/jpeg")},
        )
        if r.status_code == 409:
            raise AlreadyImported
        return Registered.model_validate(self._ok(r).json())

    def present_files(self, event_id: int) -> list[PresentPhoto]:
        return [PresentPhoto.model_validate(x) for x in self._ok(self._send("GET", f"/ingest/events/{event_id}/present")).json()]

    def replace_analysis(self, photo_id: int, analysis: Analysis, thumb: bytes, large: bytes) -> None:
        self._ok(
            self._send(
                "PUT",
                f"/ingest/photos/{photo_id}/analysis",
                data={"meta": analysis.model_dump_json()},
                files={"thumb": ("thumb.jpg", thumb, "image/jpeg"), "large": ("large.jpg", large, "image/jpeg")},
            )
        )

    def mark_uploaded(self, file_id: int, path: str) -> None:
        r = self._send("POST", f"/ingest/files/{file_id}/uploaded", json=UploadedIn(path=path).model_dump())
        if r.status_code == 404:
            raise HubError(
                f"the hub no longer knows this file (dropped while it uploaded?) — its copy on the NAS "
                f"at {path} must be deleted by hand in copyparty"
            )
        self._ok(r)

    def add_files(self, photo_id: int, files: list[FileIn], reimport: bool = False) -> list[RegisteredFile]:
        """Files a pair gained after its photo was registered. 409 with 'already has its' means the
        conflict is real (the photo already had that kind) and worth reporting, not a benign dup."""
        r = self._send(
            "POST",
            f"/ingest/photos/{photo_id}/files", params={"reimport": reimport}, json=[f.model_dump() for f in files]
        )
        if r.status_code == 409:
            raise AlreadyImported if "already imported" in r.text.lower() else HubError(
                f"the hub refused the new file: {r.text[:160]}"
            )
        return [RegisteredFile.model_validate(x) for x in self._ok(r).json()]
