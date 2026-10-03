"""Every setting proofs reads. docs/config.md is generated from this file (`proofs gen`)."""

from functools import lru_cache
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "proofs"
ENV_FILE = Path(user_config_dir(APP_NAME)) / f"{APP_NAME}.env"


class _Base(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


class CopypartySettings(_Base):
    model_config = SettingsConfigDict(env_prefix="COPYPARTY_")

    url: str = Field(
        description="Copyparty base URL, e.g. `http://copyparty:3923` on the NAS's Docker network or the LAN address from a Mac."
    )
    password: str = Field(description="Password of the `photos` service account (rwm, no delete).")
    root: str = Field(
        "/photos", description="Copyparty volume the service account owns. Event folders and `_trash/` live inside it."
    )


class HubSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="HUB_")

    password: str = Field(description="Owner login for the cull UI. The importer also sends it as a bearer token.")
    secret_key: str = Field(description="Signs session cookies. Any long random string; changing it logs you out.")
    data_dir: Path = Field(
        Path(user_data_dir(APP_NAME)), description="SQLite database, previews and face models. Back this up."
    )
    public_url: str = Field(
        "http://localhost:8000", description="Base URL strangers use, for share links and QR codes."
    )
    host: str = Field("127.0.0.1", description="Interface to bind. `0.0.0.0` inside Docker.")
    port: int = Field(8000, description="Port to bind.")
    watermark_text: str = Field(
        "",
        description="Text stamped on public downloads when an event has watermarking on, e.g. your Instagram handle.",
    )
    artist: str = Field("", description="Written to the EXIF Artist/Copyright tags of public downloads.")


class ImporterSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="IMPORTER_")

    hub_url: str = Field(description="Where the hub runs, e.g. `http://nas.local:8000`.")
    hub_password: str = Field(description="Same value as the hub's HUB_PASSWORD.")
    nas_mount: Path | None = Field(
        None,
        description="Local path where the copyparty photos volume is mounted, if any. Folders inside it are indexed in place instead of uploaded.",
    )
    port: int = Field(5180, description="Port for the import page. Always binds to localhost.")


@lru_cache
def copyparty_settings() -> CopypartySettings:
    return CopypartySettings()  # type: ignore[call-arg]


@lru_cache
def hub_settings() -> HubSettings:
    return HubSettings()  # type: ignore[call-arg]


@lru_cache
def importer_settings() -> ImporterSettings:
    return ImporterSettings()  # type: ignore[call-arg]


ALL_SETTINGS = [CopypartySettings, HubSettings, ImporterSettings]
