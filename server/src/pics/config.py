"""Every setting pics reads. docs/config.md is generated from this file (`pics gen`)."""

import os
import stat
import sys
from functools import lru_cache
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

APP_NAME = "pics"
# The OS's own place for per-user app settings (~/.config on Linux, Library/Application Support on macOS,
# AppData on Windows). PICS_CONFIG_FILE points elsewhere, e.g. to keep tests off the real file.
CONFIG_FILE = Path(os.environ.get("PICS_CONFIG_FILE") or Path(user_config_dir(APP_NAME)) / "config.toml")
SAMPLE_CONFIG = """\
[copyparty]
url = "http://nas.local:3923"
password = "..."  # the pics account in copyparty

[importer]
hub_url = "http://nas.local:8100"
hub_password = "..."  # the hub's own login, not the copyparty one
"""


def models_dir(data_dir: Path | None = None) -> Path:
    """Where the face model lives: under the hub's data dir, or the user's own data dir for the importer."""
    return (data_dir or Path(user_data_dir(APP_NAME))) / "models"


MAX_LINKS = 4  # the watermark stacks them; more would shrink every line to nothing


class ProfileLink(BaseModel):
    """One of the owner's profile links: a line of the watermark and a link in the guest footer."""

    text: str = Field(min_length=1, max_length=40)  # what both show, e.g. `@you` or `example.com`
    url: str = Field("", max_length=200)  # where the footer links; empty: plain text
    watermark: bool = True

    @field_validator("text", "url")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return value.strip()

    @field_validator("url")
    @classmethod
    def _web_address(cls, value: str) -> str:
        # Guests click this: anything but http(s) (javascript:, data:) would run in their browser.
        if value and not value.lower().startswith(("http://", "https://")):
            raise ValueError("a link's URL must start with http:// or https://")
        return value


class _Base(BaseSettings):
    model_config = SettingsConfigDict(toml_file=CONFIG_FILE, extra="ignore")

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        # Environment variables win over the file: the Docker image is configured through them
        return init_settings, env_settings, TomlConfigSettingsSource(settings_cls)


class CopypartySettings(_Base):
    model_config = SettingsConfigDict(env_prefix="COPYPARTY_", toml_table_header=("copyparty",))

    url: str = Field(
        description="Copyparty base URL. Several, separated by spaces, are tried in order and the first that answers is used, e.g. `http://10.0.0.2:3923 http://nas.local:3923` (direct cable first, then LAN). On the NAS: `http://copyparty:3923`."
    )
    password: str = Field(description="Password of the pics account in copyparty (rwm on the photos volume, no delete). Only the password is sent, so the account can have any name.")
    root: str = Field(
        "/photos", description="Copyparty volume with the photos. The pics account has rwm here: no delete."
    )
    trash_root: str = Field(
        "/photos-trash",
        description="Separate copyparty volume for culled files. The only place the pics account may delete (rwmd).",
    )


# Every OIDC setting here is needed for owner login through OIDC; the model refuses a partial set.
OIDC_FIELDS = ("oidc_issuer", "oidc_client_id", "oidc_client_secret", "oidc_users")


class HubSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="HUB_", toml_table_header=("hub",))

    password: str = Field(
        min_length=12,
        description="Owner password for the cull UI; the importer also sends it as a bearer token. At least 12 characters.",
    )
    secret_key: str = Field(
        min_length=32,
        description="Signs session cookies and photo links. `openssl rand -base64 48`; changing it logs you out.",
    )
    oidc_issuer: str | None = Field(
        None, description="Base URL of your OpenID Connect provider, e.g. `https://auth.example.com`. Any provider whose ID token carries `preferred_username` works, for example Tinyauth. Set the four oidc settings (the redirect URL is optional) or none."
    )
    oidc_client_id: str | None = Field(None, description="The client id registered with the provider, e.g. `pics`.")
    oidc_client_secret: str | None = Field(None, description="The client secret registered with the provider.")
    oidc_redirect_url: str | None = Field(
        None,
        description="Browser-visible callback `<owner app URL>/api/auth/oidc/callback`, when it must be one fixed address. Left empty, it is built from the address the browser opened the app on (https when a proxy sends X-Forwarded-Proto: https), so each address needs registering with the provider.",
    )
    oidc_users: str | None = Field(
        None,
        description="User names (`preferred_username`) allowed to log in, separated by spaces. Each is a full owner; every other account of the provider is refused.",
    )
    data_dir: Path = Field(
        Path(user_data_dir(APP_NAME)), description="SQLite database, previews and face models. Back this up."
    )
    public_url: str = Field(
        "http://localhost:8000", description="Base URL strangers use, for share links and QR codes."
    )
    host: str = Field("127.0.0.1", description="Interface to bind. `0.0.0.0` inside Docker.")
    port: int = Field(8000, description="Port for the owner app: everything, behind the owner login. For your LAN or tailnet.")
    public_port: int = Field(
        8001,
        description="Port for the guest surface: share pages and the portfolio only, no owner routes. Point a public tunnel at this one; it needs no path rules.",
    )
    links: list[ProfileLink] = Field(
        [],
        max_length=MAX_LINKS,
        description='Your profile links, at most 4, as JSON: `[{"text": "example.com", "url": "https://example.com", "watermark": true}]`. `text` is the watermark line and the home-page link text, `url` is where the home page links (empty: plain text), `watermark: false` keeps it off the photos.',
    )
    artist: str = Field("", description="Written to the EXIF Artist/Copyright tags of public downloads.")
    trash_days: int = Field(
        14,
        ge=0,
        description="Days culled files stay restorable in the trash before they're deleted for good. 0: only when you press Empty trash.",
    )
    backups_keep: int = Field(
        7,
        ge=0,
        description="Daily database snapshots kept in `<data dir>/backups`. 0: no automatic snapshots.",
    )
    alert_urls: str = Field(
        "",
        description="Where security alerts go: one or more [Apprise URLs](https://github.com/caronc/apprise/wiki), separated by spaces, e.g. `discord://id/token mailto://user:pass@gmail.com`. Empty: alerts only appear on the Security page.",
    )

    @property
    def oidc_enabled(self) -> bool:
        """Owner login through the OIDC provider is on only when all of OIDC_FIELDS are set."""
        return all(getattr(self, name) for name in OIDC_FIELDS)

    @property
    def oidc_user_list(self) -> list[str]:
        return (self.oidc_users or "").split()

    @model_validator(mode="after")
    def oidc_is_all_or_nothing(self) -> "HubSettings":
        if not self.oidc_enabled and any(getattr(self, name) for name in OIDC_FIELDS):
            raise ValueError(f"Set all of {', '.join(OIDC_FIELDS)}, or none.")
        return self


class ImporterSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="IMPORTER_", toml_table_header=("importer",))

    hub_url: str = Field(
        description="Where the hub runs, e.g. `http://nas.local:8000`. Several, separated by spaces, are tried in order like COPYPARTY_URL."
    )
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


def warn_if_config_is_readable_by_others() -> None:
    """The file holds passwords. Say so on stderr rather than refuse to start. (Windows has no such mode bits.)"""
    if sys.platform != "win32" and CONFIG_FILE.exists() and CONFIG_FILE.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(
            f"warning: {CONFIG_FILE} holds passwords but other users can read it. Run: chmod 600 '{CONFIG_FILE}'",
            file=sys.stderr,
        )


def create_config_file() -> bool:
    """Write a starter settings file readable only by you. False, touching nothing, if one exists."""
    if CONFIG_FILE.exists():
        return False
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(CONFIG_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(SAMPLE_CONFIG)
    return True
