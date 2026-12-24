"""`pics check`: where each importer setting came from, whether the hub and copyparty accept them, and whether exiftool is there.

Never prints a secret, only its length, so the output is safe to paste.
"""

import os
import shutil
import tomllib

from pics import config
from pics.analysis.metadata import EXIFTOOL_MISSING
from pics.config import CopypartySettings, ImporterSettings
from pics.importer.hub_client import HubClient, HubError
from pics.storage.copyparty import Copyparty

SECRET_NAMES = {"password", "hub_password"}


def _source(cls: type, name: str, in_file: dict) -> str:
    var = f"{cls.model_config['env_prefix']}{name.upper()}"
    if var in os.environ:
        return f"environment variable {var}, which overrides the settings file"
    if name in in_file:
        return "settings file"
    return "default"


def _describe(settings, names: list[str]) -> list[str]:
    cls, table = type(settings), type(settings).model_config["toml_table_header"][0]
    in_file = tomllib.loads(config.CONFIG_FILE.read_text()).get(table, {}) if config.CONFIG_FILE.exists() else {}
    out = []
    for name in names:
        value = getattr(settings, name)
        shown = f"{len(value)} character{'' if len(value) == 1 else 's'}" if name in SECRET_NAMES else value
        out.append(f"  [{table}] {name}: {shown}  <- {_source(cls, name, in_file)}")
    return out


def _hub(settings: ImporterSettings) -> str:
    try:
        client = HubClient(settings.hub_url, settings.hub_password)
        return f"  Hub at {client.url}: accepted the password ({len(client.events())} events)"
    except HubError as e:
        return f"  Hub: {e}"
    except Exception as e:
        return f"  Hub: can't reach {settings.hub_url}: {e}"


def _copyparty(settings: CopypartySettings) -> str:
    try:
        client = Copyparty(settings)
        if client.can_list(settings.root):
            return f"  copyparty at {client.url}: the account can see {settings.root}"
        return f"  copyparty at {client.url}: answered, but the account can't see {settings.root} (wrong password?)"
    except Exception as e:
        return f"  copyparty: can't reach {settings.url}: {e}"


def _exiftool() -> str:
    path = shutil.which("exiftool")
    return f"  exiftool: {path}" if path else f"  {EXIFTOOL_MISSING}"


def run_check(importer: ImporterSettings, copyparty: CopypartySettings) -> list[str]:
    found = "found" if config.CONFIG_FILE.exists() else "not found"
    return [
        f"Settings file: {config.CONFIG_FILE} ({found})",
        *_describe(importer, ["hub_url", "hub_password"]),
        *_describe(copyparty, ["url", "password"]),
        _hub(importer),
        _copyparty(copyparty),
        _exiftool(),
    ]
