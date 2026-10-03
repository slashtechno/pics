"""Render generated files from the code that declares them. Run through `proofs gen`."""

import json
import tempfile
from pathlib import Path

from proofs.config import (
    ALL_SETTINGS,
    CopypartySettings,
    HubSettings,
    ImporterSettings,
)


def render_config_doc() -> str:
    lines = [
        "<!-- Generated from server/src/proofs/config.py by `uv run proofs gen`. Edit that file, not this one. -->",
        "# Configuration",
        "",
        "Set these in `~/.config/proofs/config.toml` (`$XDG_CONFIG_HOME/proofs/config.toml` if that is set), or as "
        "environment variables, which win over the file and are how the Docker image is configured. "
        "In the file, each section below is a table, and a key is the variable name without its prefix, lowercase: "
        "`COPYPARTY_URL` is `url` under `[copyparty]`. It holds passwords, so `chmod 600` it. "
        "Settings marked required have no default.",
        "",
        "```toml",
        "[copyparty]",
        'url = "http://nas.local:3923"',
        'password = "..."',
        "",
        "[importer]",
        'hub_url = "http://nas.local:8100"',
        'hub_password = "..."',
        "```",
        "",
    ]
    for cls in ALL_SETTINGS:
        prefix = cls.model_config["env_prefix"]
        lines += [
            f"## {cls.__name__.removesuffix('Settings')}",
            "",
            "| Variable | Default | Meaning |",
            "|---|---|---|",
        ]
        for name, field in cls.model_fields.items():
            default = "required" if field.is_required() else f"`{field.default}`"
            if isinstance(field.default, Path):
                default = "user data folder"
            lines.append(f"| `{prefix}{name.upper()}` | {default} | {field.description} |")
        lines.append("")
    return "\n".join(lines)


def render_openapi() -> dict[str, str]:
    from proofs.hub.app import create_app as hub_app
    from proofs.importer.app import create_app as importer_app

    cp = CopypartySettings.model_construct(url="http://x", password="x", root="/photos")
    with tempfile.TemporaryDirectory() as tmp:
        hub = hub_app(HubSettings.model_construct(**_hub_defaults(Path(tmp))), cp, start_background=False)
        importer = importer_app(
            ImporterSettings.model_construct(hub_url="http://x", hub_password="x", nas_mount=None, port=0),
            cp,
            Path(tmp),
        )
        return {"hub": _dump(hub.openapi()), "importer": _dump(importer.openapi())}


def _hub_defaults(data_dir: Path) -> dict:
    defaults = {n: f.default for n, f in HubSettings.model_fields.items() if not f.is_required()}
    return {**defaults, "password": "x", "secret_key": "x", "data_dir": data_dir}


def _dump(schema: dict) -> str:
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"
