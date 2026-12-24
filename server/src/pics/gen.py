"""Render generated files from the code that declares them. Run through `pics gen`."""

import json
import sys
import tempfile
from pathlib import Path

from pics.config import (
    ALL_SETTINGS,
    SAMPLE_CONFIG,
    CopypartySettings,
    HubSettings,
    ImporterSettings,
)

GENERATED = {
    "config": Path(__file__).resolve().parents[3] / "docs" / "config.md",
    "hub": Path(__file__).resolve().parents[3] / "web" / "openapi" / "hub.json",
    "importer": Path(__file__).resolve().parents[3] / "web" / "openapi" / "importer.json",
}


def render_config_doc() -> str:
    lines = [
        "<!-- Generated from server/src/pics/config.py by `uv run --project server pics gen`. Edit that file, not this one. -->",
        "# Configuration",
        "",
        "Set these in `config.toml` in your user's settings folder for apps, or as environment variables, which win "
        "over the file and are how the Docker image is configured. `uv run --project server pics config` creates the file with "
        "permissions that keep other users out (it holds passwords) and prints where it is. "
        "In the file, each section below is a table, and a key is the variable name without its prefix, lowercase: "
        "`COPYPARTY_URL` is `url` under `[copyparty]`. Settings marked required have no default.",
        "",
        "```toml",
        *SAMPLE_CONFIG.splitlines(),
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
    from pics.hub.app import create_app as hub_app
    from pics.importer.app import create_app as importer_app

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


def generate(check: bool) -> int:
    """Write every generated file that is out of date; with `check`, only report them. Returns the exit code."""
    outputs = {"config": render_config_doc(), **render_openapi()}
    stale = [
        name for name, text in outputs.items() if not GENERATED[name].exists() or GENERATED[name].read_text() != text
    ]
    if check:
        for name in stale:
            print(f"{GENERATED[name]} is out of date: run `uv run --project server pics gen`", file=sys.stderr)
        return 1 if stale else 0
    for name in stale:
        GENERATED[name].parent.mkdir(parents=True, exist_ok=True)
        GENERATED[name].write_text(outputs[name])
        print(f"wrote {GENERATED[name]}")
    return 0
