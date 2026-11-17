"""The container setup (roadmap B): the app's three container hooks, and the safety properties of the Docker files.

Docker itself is not run here (no network, no daemon in CI's unit job); the files are checked as text, which is enough
for what must never change: the port is published on 127.0.0.1 only, and no secret ends up in the image."""
import json
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

from helpers import close_env, make_env
from moodle_app import config
from moodle_app.host.bridge import HostBridge, get_bridge
from moodle_app.web import server

ROOT = Path(__file__).resolve().parents[2]


def get(port, path, token=None, host=None):
    headers = {**({"X-Token": token} if token else {}), **({"Host": host} if host else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers), timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_the_server_listens_on_loopback_unless_the_image_says_otherwise(tmp_path, monkeypatch):
    monkeypatch.delenv("MOODLE_APP_BIND", raising=False)
    assert server.bind_address() == "127.0.0.1"
    monkeypatch.setenv("MOODLE_APP_BIND", "0.0.0.0")
    assert server.bind_address() == "0.0.0.0"
    env = make_env(tmp_path)
    try:
        app, srv = server.make_server(env.ctx, bridge=HostBridge(tmp_path / "trash"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = server.Handler.port
        assert srv.server_address[0] == "0.0.0.0"
        # every other rule is unchanged: no token, a foreign Host header -> refused
        assert get(port, "/api/badges") == 403
        assert get(port, "/api/badges", app.token, host=f"192.168.1.5:{port}") == 403
        assert get(port, "/api/badges", app.token) == 200
        srv.shutdown()
        srv.server_close()
    finally:
        close_env(env)


def test_the_mounted_study_folder_is_the_default_and_settings_still_win(tmp_path, monkeypatch):
    home, study, other = tmp_path / "home", tmp_path / "study", tmp_path / "other"
    for d in (home, study, other):
        d.mkdir()
    monkeypatch.setenv("MOODLE_APP_STUDY", str(study))
    assert config.load(home).dest_root == study                                   # a first run in the container
    assert next(f for f in config.editable(config.load(home))["fields"] if f["key"] == "dest_root")["value"] == str(study)
    (home / "config.json").write_text(json.dumps({"dest_root": str(other)}))
    assert config.load(home).dest_root == other                                   # chosen in Settings: kept
    monkeypatch.delenv("MOODLE_APP_STUDY")
    (home / "config.json").write_text("{}")
    assert config.load(home).dest_root is None


def test_deleted_files_go_to_the_data_folder_in_the_container(tmp_path, monkeypatch):
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")
    b = get_bridge(tmp_path)
    assert type(b) is HostBridge and b.trash_dir == tmp_path / "trash"
    f = tmp_path / "x.txt"
    f.write_text("x")
    b.trash(f)
    assert (tmp_path / "trash" / "x.txt").exists() and not f.exists()


def test_compose_publishes_on_loopback_only_and_keeps_secrets_out_of_the_image():
    compose = (ROOT / "compose.yaml").read_text()
    ports = re.findall(r'^\s*-\s*"([^"]*:\d*[^"]*)"\s*(?:#.*)?$', compose.split("ports:", 1)[1].split("env_file:", 1)[0], re.M)
    assert ports and all(p.startswith("127.0.0.1:") for p in ports), ports
    assert compose.count("ports:") == 1                                           # the voice engine is not published at all
    assert "network_mode" not in compose and "privileged" not in compose
    assert "cap_drop: [ALL]" in compose and "no-new-privileges:true" in compose
    assert not re.search(r"(CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_API_KEY)\s*[:=]\s*\S", compose)     # secrets come from .env only
    docker = (ROOT / "Dockerfile").read_text()
    assert "MOODLE_APP_BIND=0.0.0.0" in docker and "USER app" in docker
    assert not re.search(r"^\s*(ENV|ARG)\s+.*(TOKEN|API_KEY)", docker, re.M)
    assert not re.search(r"^COPY\s+(\.|\./)\s", docker, re.M)                    # never the whole folder: only the package
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert {".env", "data/", ".venv/", ".git/", "config.json", "token", "web_token", ".llm_key"} <= set(ignored)
    assert ".env" in (ROOT / ".gitignore").read_text().split() and "/data/" in (ROOT / ".gitignore").read_text().split()
    example = (ROOT / ".env.example").read_text()
    assert re.search(r"^# CLAUDE_CODE_OAUTH_TOKEN=\s*(#.*)?$", example, re.M) and re.search(r"^# ANTHROPIC_API_KEY=\s*(#.*)?$", example, re.M)
