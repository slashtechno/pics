"""When no configured URL answers, an import fails once up front naming each URL; the hub still starts."""

import pytest
from fastapi.testclient import TestClient

from pics.config import CopypartySettings, ImporterSettings
from pics.importer import app as importer_app
from pics.importer.hub_client import HubClient, HubError
from pics.net import Unreachable, first_reachable
from pics.storage.copyparty import Copyparty, CopypartyError
from tests.conftest import OWNER_PW

DEAD_A = "http://nonexistent.invalid:3923"
DEAD_B = "http://also-nonexistent.invalid:3923"


def test_strict_raises_once_naming_every_url():
    with pytest.raises(Unreachable) as e:
        first_reachable([DEAD_A, DEAD_B], strict=True)
    assert str(e.value) == f"{DEAD_A} (name does not resolve), {DEAD_B} (name does not resolve)"


def test_not_strict_keeps_the_last_url():
    assert first_reachable([DEAD_A, DEAD_B + "/"]) == DEAD_B


def test_a_later_url_that_answers_is_returned_even_when_strict(copyparty_server):
    assert first_reachable([DEAD_A, copyparty_server["url"] + "/"], strict=True) == copyparty_server["url"]


def test_copyparty_strict_raises_a_storage_error_naming_the_urls(cp_settings):
    dead = CopypartySettings.model_construct(**{**cp_settings.model_dump(), "url": f"{DEAD_A} {DEAD_B}"})
    with pytest.raises(CopypartyError, match="can't reach copyparty at any of: .*nonexistent.*also-nonexistent"):
        Copyparty(dead, strict=True)
    assert Copyparty(dead).url == DEAD_B  # the hub starts with the NAS down


def test_hub_client_strict_raises_a_hub_error():
    with pytest.raises(HubError, match="can't reach the hub at any of: .*nonexistent"):
        HubClient(DEAD_A, "pw", strict=True)
    assert HubClient(DEAD_A, "pw").url == DEAD_A


def test_starting_an_import_with_the_nas_down_answers_once_with_every_url(live_hub, cp_settings, tmp_path):
    dead = CopypartySettings.model_construct(**{**cp_settings.model_dump(), "url": f"{DEAD_A} {DEAD_B}"})
    settings = ImporterSettings.model_construct(hub_url=live_hub, hub_password=OWNER_PW, nas_mount=None, port=0)
    client = TestClient(importer_app.create_app(settings, dead, tmp_path))
    r = client.post("/api/import/start", json={"path": str(tmp_path), "event_id": 1})
    assert r.status_code == 502
    assert DEAD_A in r.json()["detail"] and DEAD_B in r.json()["detail"]
    assert client.get("/api/import/status").json()["phase"] == "idle"
