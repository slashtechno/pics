"""Every setting pics reads. docs/config.md is generated from this file (`pics gen`)."""

import os
import stat
import sys
from functools import lru_cache
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir
from pydantic import Field, model_validator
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
password = "..."  # the copyparty `photos` account

[importer]
hub_url = "http://nas.local:8100"
hub_password = "..."  # the hub's own login, not the copyparty one
"""


def models_dir(data_dir: Path | None = None) -> Path:
    """Where the face model lives: under the hub's data dir, or the user's own data dir for the importer."""
    return (data_dir or Path(user_data_dir(APP_NAME))) / "models"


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
    password: str = Field(description="Password of the `photos` service account (rwm, no delete).")
    root: str = Field(
        "/photos", description="Copyparty volume with the photos. The service account has rwm here: no delete."
    )
    trash_root: str = Field(
        "/photos-trash",
        description="Separate copyparty volume for culled files. The only place the service account may delete (rwmd).",
    )


# Every OIDC setting is needed for owner login through OIDC; the model refuses a partial set.
OIDC_FIELDS = ("oidc_issuer", "oidc_client_id", "oidc_client_secret", "oidc_redirect_url", "oidc_owner")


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
    # Tinyauth's base URL; owner login through OIDC is on only when all five oidc_ settings are set.
    oidc_issuer: str | None = Field(
        None, description="Tinyauth's base URL, e.g. `https://auth.example.com`. Set all five oidc settings or none."
    )
    # The client declared in Tinyauth for pics.
    oidc_client_id: str | None = Field(None, description="OIDC client id declared in Tinyauth, e.g. `pics`.")
    # That client's secret.
    oidc_client_secret: str | None = Field(None, description="The client's secret from Tinyauth.")
    # Where Tinyauth sends the browser back; it must match the address registered in Tinyauth.
    oidc_redirect_url: str | None = Field(
        None,
        description="Browser-visible callback: `<owner app URL>/api/auth/oidc/callback`. It must equal the redirect address registered in Tinyauth.",
    )
    # The one Tinyauth account allowed in: its email or preferred username.
    oidc_owner: str | None = Field(
        None,
        description="The Tinyauth account allowed to log in: its email or preferred username. Other Tinyauth accounts are refused.",
    )
    data_dir: Path = Field(
        Path(user_data_dir(APP_NAME)), description="SQLite database, previews and face models. Back this up."
    )
    public_url: str = Field(
        "http://localhost:8000", description="Base URL strangers use, for share links and QR codes."
    )
    host: str = Field("127.0.0.1", description="Interface to bind. `0.0.0.0` inside Docker.")
    port: int = Field(8000, description="Port for the owner app: everything, password- or Tinyauth-gated. LAN/tailnet.")
    public_port: int = Field(
        8001,
        description="Port for the guest surface: share pages and the portfolio only — no owner routes exist there. Point a tunnel/Cloudflare at this one; it needs no path allowlist.",
    )
    website: str = Field(
        "",
        description="Your website, e.g. `example.com`. Watermarked on downloads as `example.com` and linked from the home page.",
    )
    instagram: str = Field(
        "",
        description="Your Instagram handle, e.g. `@you` or `instagram.com/you`. Watermarked as `@you` and linked from the home page.",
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
        """Owner login through Tinyauth is on only when every OIDC setting is set."""
        return all(getattr(self, name) for name in OIDC_FIELDS)

    @model_validator(mode="after")
    def oidc_is_all_or_nothing(self) -> "HubSettings":
        if not self.oidc_enabled and any(getattr(self, name) for name in OIDC_FIELDS):
            raise ValueError(
                "Set all of oidc_issuer, oidc_client_id, oidc_client_secret, oidc_redirect_url and oidc_owner, or none."
            )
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
