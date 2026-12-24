"""Command-line entry points: snapshot-db and verify refuse a missing database, and missing or wrong settings are
explained."""

import pytest

from pics import config, main


def test_snapshot_and_verify_refuse_a_missing_database(hub_settings, tmp_path, monkeypatch):
    monkeypatch.setattr("pics.config.hub_settings", lambda: hub_settings)
    with pytest.raises(SystemExit, match="no database"):
        main(["snapshot-db", str(tmp_path / "out.db")])
    with pytest.raises(SystemExit, match="no database"):
        main(["verify", str(tmp_path / "a.jpg")])
    assert not (hub_settings.data_dir / "pics.db").exists()


@pytest.fixture
def fresh_settings():
    """The settings loaders remember their answer for the whole process; these tests need them to look again."""
    loaders = (config.copyparty_settings, config.hub_settings, config.importer_settings)
    for load in loaders:
        load.cache_clear()
    yield
    for load in loaders:
        load.cache_clear()


@pytest.mark.parametrize(
    ("command", "variable"),
    [
        (["importer"], "IMPORTER_HUB_URL"),
        (["reanalyze", "1"], "IMPORTER_HUB_URL"),
        (["reindex"], "COPYPARTY_PASSWORD"),
        (["check"], "COPYPARTY_URL"),
        (["hub"], "HUB_SECRET_KEY"),
        (["verify", "x.jpg"], "HUB_PASSWORD"),
        (["snapshot-db", "x.db"], "HUB_PASSWORD"),
    ],
)
def test_every_command_names_the_missing_settings_instead_of_a_traceback(command, variable, fresh_settings):
    with pytest.raises(SystemExit, match=f"{variable} .*required"):
        main(command)


def test_a_bad_setting_is_named_with_the_reason_and_never_its_value(fresh_settings, monkeypatch):
    monkeypatch.setenv("HUB_PASSWORD", "tooshort")
    monkeypatch.setenv("HUB_SECRET_KEY", "k" * 32)
    monkeypatch.setenv("HUB_LINKS", "not json")
    with pytest.raises(SystemExit) as links:
        main(["hub"])
    assert "links" in str(links.value) and "COPYPARTY_PASSWORD" in str(links.value)  # every problem at once
    monkeypatch.delenv("HUB_LINKS")
    with pytest.raises(SystemExit) as password:
        main(["hub"])
    assert "HUB_PASSWORD ([hub] password)" in str(password.value) and "12 characters" in str(password.value)
    assert "tooshort" not in str(password.value)


def test_a_typo_in_the_settings_file_names_the_file_and_the_line(fresh_settings):
    config.CONFIG_FILE.write_text('[importer]\nhub_url = "http://nas.local:8000\n')
    try:
        with pytest.raises(SystemExit) as e:
            main(["check"])
    finally:
        config.CONFIG_FILE.unlink()
    assert str(config.CONFIG_FILE) in str(e.value) and "line 2" in str(e.value)


def test_reindex_explains_a_wrong_password(importer_settings, cp_settings, tmp_path, monkeypatch):
    settings = importer_settings.model_copy(update={"hub_password": "wrong", "nas_mount": tmp_path})
    monkeypatch.setattr(config, "importer_settings", lambda: settings)
    monkeypatch.setattr(config, "copyparty_settings", lambda: cp_settings)
    monkeypatch.setattr("shutil.which", lambda name: f"/usr/bin/{name}")
    with pytest.raises(SystemExit, match="rejected the password"):
        main(["reindex"])
