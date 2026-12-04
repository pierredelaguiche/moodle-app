import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from studyhall.services import addons
from studyhall.tts import providers as tts

FAKE_KOKORO = Path(__file__).resolve().parent.parent / "fake_kokoro"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="fake installers are shell scripts")

UV = r'''#!/bin/sh
mkdir -p "$UV_INSTALL_DIR"
cat > "$UV_INSTALL_DIR/uv" <<'UVEOF'
#!/bin/sh
echo "uv $@"
if [ "$1" = venv ]; then
  for last; do :; done
  mkdir -p "$last/bin"
  printf '#!/bin/sh\nPYTHONPATH="%s" exec "%s" "$@"\n' "$FAKE_KOKORO" "$REAL_PY" > "$last/bin/python"
  chmod +x "$last/bin/python"
fi
UVEOF
chmod +x "$UV_INSTALL_DIR/uv"
'''
CLAUDE = r'''#!/bin/sh
mkdir -p "$HOME/.local/bin"
printf '#!/bin/sh\necho fake claude\n' > "$HOME/.local/bin/claude"
chmod +x "$HOME/.local/bin/claude"
echo installed
'''


@pytest.fixture
def box(tmp_path, monkeypatch):
    (tmp_path / "uv.sh").write_text(UV)
    (tmp_path / "claude.sh").write_text(CLAUDE)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("FAKE_KOKORO", str(FAKE_KOKORO))
    monkeypatch.setenv("REAL_PY", sys.executable)
    monkeypatch.delenv("TTS_BASE_URL", raising=False)
    s = SimpleNamespace(home=tmp_path / "data", addons={"uv_installer": (tmp_path / "uv.sh").as_uri(), "claude_installer": (tmp_path / "claude.sh").as_uri(),
                                                         "local_servers": []})
    a = addons.Addons(s)
    yield a
    a.stop_voice()


def test_claude_code_installs_from_the_configured_installer(box, monkeypatch):
    from studyhall.llm import providers
    monkeypatch.setattr(providers, "CLI_DIRS", ("~/.local/bin",))
    assert not box.status()["claude"]["installed"]
    assert box.install_claude()["path"].endswith("/.local/bin/claude")
    st = box.status()["claude"]
    assert st["installed"] and st["size"] > 0


def test_kokoro_installs_in_the_data_folder_runs_as_a_voice_server_and_is_removed(box):
    assert not box.status()["kokoro"]["installed"]
    assert box.voice_cfg({"provider": "auto"}) == {"provider": "auto"}
    box.install_kokoro()
    st = box.status()["kokoro"]
    assert st["installed"] and not st["running"] and (box.root / "bin" / "uv").exists()
    assert box.voice_cfg({}, start=False) is None
    cfg = box.voice_cfg({"provider": "auto", "format": "wav"})
    assert cfg["base_url"].startswith("http://127.0.0.1:") and cfg["local"] is True
    e = tts.make_engine(cfg)
    assert not e.remote and "af_heart" in e.voices()
    assert tts.wav_seconds(e.speak("Hello there.", "bf_emma")) == pytest.approx(0.1, abs=0.01)
    assert box.status()["kokoro"]["running"]
    assert box.voice_cfg({"base_url": "http://elsewhere:8880/v1"}) == {"base_url": "http://elsewhere:8880/v1"}
    box.remove_kokoro()
    assert not box.status()["kokoro"]["installed"] and not box.venv.exists()


def test_voice_server_is_not_started_when_switched_off(box):
    box.install_kokoro()
    box.settings.addons["voice_autostart"] = False
    assert box.voice_cfg({}) == {}


def test_local_model_servers_are_detected_by_their_model_list():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            data = json.dumps({"data": [{"id": "llama3.2"}]}).encode() if self.path == "/v1/models" else b""
            self.send_response(200 if data else 404)
            self.end_headers()
            self.wfile.write(data)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        from studyhall.llm import providers
        found = providers.local_servers([["Ollama", f"http://127.0.0.1:{srv.server_address[1]}/v1"], ["LM Studio", "http://127.0.0.1:9/v1"]])
    finally:
        srv.shutdown()
    assert found[0] == {"name": "Ollama", "base_url": found[0]["base_url"], "running": True, "models": ["llama3.2"]}
    assert found[1]["running"] is False and found[1]["models"] == []
