import os
import subprocess
import sys

from studyhall import config


def test_old_data_folder_and_database_are_kept(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDYHALL_HOME", raising=False)
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert config.default_home() == tmp_path / "studyhall"
    (tmp_path / "moodle-app").mkdir()
    assert config.default_home() == tmp_path / "moodle-app"
    (tmp_path / "studyhall").mkdir()
    assert config.default_home() == tmp_path / "studyhall"
    s = config.Settings(home=tmp_path)
    assert s.db_path.name == "studyhall.db"
    (tmp_path / "moodle_app.db").write_text("")
    assert s.db_path.name == "moodle_app.db"


def test_old_environment_names_still_work(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("STUDYHALL_", "MOODLE_APP_"))}
    env["MOODLE_APP_HOME"] = str(tmp_path)
    out = subprocess.run([sys.executable, "-c", "import studyhall.config as c; print(c.default_home())"], env=env, capture_output=True, text=True)
    assert out.stdout.strip() == str(tmp_path)
