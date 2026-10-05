"""Settings: the TOML file, the environment over it, the file's permissions, and an empty URL."""

import stat
import sys

import pytest
from pydantic_settings import SettingsConfigDict

from pics.net import first_reachable
from pics.storage import open_storage


def test_settings_come_from_the_toml_file_and_the_environment_wins(tmp_path, monkeypatch):
    from pics.config import CopypartySettings

    file = tmp_path / "config.toml"
    file.write_text(
        '[copyparty]\nurl = "http://from-file:3923"\npassword = "file-pw"\n[hub]\npassword = "ignored here"\n'
    )

    class FromFile(CopypartySettings):
        model_config = SettingsConfigDict(toml_file=file)

    assert (FromFile().url, FromFile().password) == ("http://from-file:3923", "file-pw")
    monkeypatch.setenv("COPYPARTY_URL", "http://from-env:3923")
    assert (FromFile().url, FromFile().password) == ("http://from-env:3923", "file-pw")


def test_warns_when_the_settings_file_is_readable_by_others(tmp_path, monkeypatch, capsys):
    from pics import config

    file = tmp_path / "config.toml"
    file.write_text("")
    monkeypatch.setattr(config, "CONFIG_FILE", file)
    file.chmod(0o644)
    config.warn_if_config_is_readable_by_others()
    assert "chmod 600" in capsys.readouterr().err
    file.chmod(stat.S_IRUSR | stat.S_IWUSR)
    config.warn_if_config_is_readable_by_others()
    assert capsys.readouterr().err == ""


def test_config_command_creates_a_private_starter_file_once(tmp_path, monkeypatch):
    from pics import config

    file = tmp_path / "nested" / "config.toml"
    monkeypatch.setattr(config, "CONFIG_FILE", file)
    assert config.create_config_file() is True
    assert "[copyparty]" in file.read_text()
    if sys.platform != "win32":
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    file.write_text("mine")
    assert config.create_config_file() is False and file.read_text() == "mine"


def test_an_empty_url_setting_says_so(cp_settings):
    with pytest.raises(ValueError, match="no URL"):
        first_reachable([])
    with pytest.raises(ValueError, match="no URL"):
        open_storage(cp_settings.model_copy(update={"url": "  "}))
