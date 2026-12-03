import json

from moodle_app import config


def _docker(monkeypatch, tmp_path, home=False):
    study, host_home = tmp_path / "study", tmp_path / "host"
    study.mkdir(); host_home.mkdir()
    pairs = [(str(study), "MOODLE_APP_STUDY_HOST")] + ([(str(host_home), "MOODLE_APP_HOME_HOST")] if home else [])
    monkeypatch.setattr(config, "MOUNTS", tuple(pairs))
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")
    monkeypatch.setenv("MOODLE_APP_STUDY_HOST", "/Users/me/Uni")
    monkeypatch.setenv("MOODLE_APP_HOME_HOST", "/Users/me")
    return study, host_home


def test_saved_mac_path_is_found_inside_the_study_mount(monkeypatch, tmp_path):
    study, _ = _docker(monkeypatch, tmp_path)
    (study / "Year 3").mkdir()
    assert config.to_container("/Users/me/Uni/Year 3") == study / "Year 3"
    assert config.to_container("/Users/me/Uni") == study
    assert config.to_host(study / "Year 3").as_posix() == "/Users/me/Uni/Year 3"


def test_home_mount_reaches_folders_outside_study_dir(monkeypatch, tmp_path):
    study, home = _docker(monkeypatch, tmp_path, home=True)
    (home / "Desktop" / "Work").mkdir(parents=True)
    assert config.to_container("/Users/me/Desktop/Work") == home / "Desktop" / "Work"
    assert config.to_container("/Users/me/Uni") == study


def test_load_uses_the_container_path_and_settings_store_the_mac_path(monkeypatch, tmp_path):
    study, _ = _docker(monkeypatch, tmp_path)
    (study / "Y3").mkdir()
    app_home = tmp_path / "data"; app_home.mkdir()
    (app_home / "config.json").write_text(json.dumps({"dest_root": "/Users/me/Uni/Y3"}))
    s = config.load(app_home)
    assert s.dest_root == study / "Y3" and s.require_root() == study / "Y3"
    v = next(f for f in config.editable(s)["fields"] if f["key"] == "dest_root")["value"]
    assert v == "/Users/me/Uni/Y3"


def test_unreachable_folder_says_what_to_do(monkeypatch, tmp_path):
    _docker(monkeypatch, tmp_path)
    app_home = tmp_path / "data"; app_home.mkdir()
    (app_home / "config.json").write_text(json.dumps({"dest_root": "/Users/me/Elsewhere"}))
    try:
        config.load(app_home).require_root()
    except config.ConfigError as e:
        assert "STUDY_DIR" in str(e) and "home folder" in str(e)
    else:
        raise AssertionError("expected ConfigError")


def test_native_paths_are_untouched(monkeypatch, tmp_path):
    monkeypatch.delenv("MOODLE_APP_CONTAINER", raising=False)
    assert config.to_container("/Users/me/Uni") == config.Path("/Users/me/Uni")
    assert config.to_host(tmp_path) == tmp_path
