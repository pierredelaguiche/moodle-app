from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from ..host import procs
from ..llm import providers as llm
from ..tts import providers as tts

SERVER = Path(__file__).resolve().parent.parent / "tts" / "kokoro_server.py"
WIN = os.name == "nt"
DEFAULTS = {
    "claude_installer": "https://claude.ai/install.ps1" if WIN else "https://claude.ai/install.sh",
    "uv_installer": "https://astral.sh/uv/install.ps1" if WIN else "https://astral.sh/uv/install.sh",
    "kokoro_python": "3.12",
    "kokoro_packages": ["kokoro>=0.9.4", "lameenc", "pip"],
    "voice_autostart": True,
    "local_servers": [["Ollama", "http://127.0.0.1:11434/v1"], ["LM Studio", "http://127.0.0.1:1234/v1"], ["llama.cpp", "http://127.0.0.1:8080/v1"]],
}
APPS = {"Ollama": (["/Applications/Ollama.app"], "ollama", "https://ollama.com/download"),
        "LM Studio": (["/Applications/LM Studio.app", "~/.lmstudio"], "lms", "https://lmstudio.ai"),
        "llama.cpp": ([], "llama-server", "https://github.com/ggml-org/llama.cpp")}
SIZES = {"claude": 230, "kokoro": 1200}


def size_of(*paths):
    total = 0
    for p in paths:
        p = Path(p)
        if p.is_file():
            total += p.stat().st_size
        elif p.is_dir():
            for root, _, files in os.walk(p):
                for f in files:
                    try:
                        total += os.lstat(os.path.join(root, f)).st_size
                    except OSError:
                        pass
    return total


class Addons:

    def __init__(self, settings):
        self.settings = settings
        self.proc, self.url, self.lock = None, "", threading.Lock()
        atexit.register(self.stop_voice)

    @property
    def cfg(self):
        return {**DEFAULTS, **(getattr(self.settings, "addons", None) or {})}

    @property
    def root(self):
        return Path(self.settings.home) / "addons"

    @property
    def venv(self):
        return self.root / "kokoro"

    @property
    def python(self):
        return self.venv / ("Scripts/python.exe" if WIN else "bin/python")

    def env(self):
        return {**os.environ, "HF_HOME": str(self.root / "hf"), "UV_PYTHON_INSTALL_DIR": str(self.root / "python"), "UV_CACHE_DIR": str(self.root / "cache"),
                "UV_INSTALL_DIR": str(self.root / "bin"), "INSTALLER_NO_MODIFY_PATH": "1", "UV_NO_MODIFY_PATH": "1", "PYTHONUNBUFFERED": "1"}

    def status(self):
        claude = llm.find_claude_cli()
        real = Path(claude).resolve() if claude else None
        cl_size = size_of(real.parent if real and "versions" in real.parts else real) if real else 0
        voice_on = self.proc is not None and self.proc.poll() is None
        servers = llm.local_servers(self.cfg["local_servers"])
        for s in servers:
            paths, cmd, link = APPS.get(s["name"], ([], "", ""))
            s["installed"] = s["running"] or bool(cmd and shutil.which(cmd)) or any(Path(p).expanduser().exists() for p in paths)
            s["link"] = link
        return {"desktop": os.environ.get("STUDYHALL_DESKTOP") == "1", "docker": bool(os.environ.get("STUDYHALL_CONTAINER")), "mac": sys.platform == "darwin",
                "claude": {"installed": bool(claude), "path": claude or "", "size": cl_size, "estimate": SIZES["claude"] * 2 ** 20, "source": self.cfg["claude_installer"]},
                "kokoro": {"installed": self.kokoro_installed(), "running": voice_on, "url": self.url if voice_on else "",
                           "size": size_of(self.venv, self.root / "python", self.root / "hf", self.root / "bin"), "estimate": SIZES["kokoro"] * 2 ** 20,
                           "source": "PyPI: " + ", ".join(self.cfg["kokoro_packages"]), "folder": str(self.root)},
                "local": servers}

    def kokoro_installed(self):
        return self.python.exists() and (self.venv / ".studyhall-ready").exists()

    def _fetch(self, url, dest):
        with urllib.request.urlopen(url, timeout=60) as r:
            dest.write_bytes(r.read())
        return dest

    def _run(self, cmd, check, env=None):
        print("$ " + " ".join(str(c) for c in cmd))
        proc = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env or self.env(),
                                text=True, errors="replace", **procs.GROUP)
        try:
            for line in proc.stdout:
                print(line.rstrip())
                check()
            proc.wait()
        except BaseException:
            procs.end_tree(proc, force=True)
            raise
        if proc.returncode:
            raise RuntimeError(f"{Path(str(cmd[0])).name} stopped with code {proc.returncode}")

    def _script(self, url, check, env=None):
        with tempfile.TemporaryDirectory() as d:
            f = self._fetch(url, Path(d) / ("install.ps1" if WIN else "install.sh"))
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", f] if WIN else ["sh", f]
            self._run(cmd, check, env)

    def install_claude(self, check=lambda: None, detail=lambda t: None):
        detail("Running the Claude Code installer")
        self._script(self.cfg["claude_installer"], check, {**os.environ})
        found = llm.find_claude_cli()
        if not found:
            raise RuntimeError("the installer finished but the claude command was not found")
        return {"path": found}

    def sign_in_claude(self):
        claude = llm.find_claude_cli()
        if not claude:
            raise ValueError("Install Claude Code first.")
        if sys.platform != "darwin":
            return {"opened": False, "command": claude}
        self.root.mkdir(parents=True, exist_ok=True)
        f = self.root / "claude-sign-in.command"
        f.write_text(f'#!/bin/sh\nclear\necho "Sign in to Claude, then close this window."\nexec "{claude}"\n')
        f.chmod(0o700)
        subprocess.run(["open", str(f)], check=False)
        return {"opened": True, "command": claude}

    def uv(self):
        own = self.root / "bin" / ("uv.exe" if WIN else "uv")
        return own if own.exists() else shutil.which("uv")

    def install_kokoro(self, check=lambda: None, detail=lambda t: None):
        self.root.mkdir(parents=True, exist_ok=True)
        uv = self.uv()
        if not uv:
            detail("Installing uv (Python installer)")
            self._script(self.cfg["uv_installer"], check)
            uv = self.uv()
            if not uv:
                raise RuntimeError("the uv installer finished but uv was not found")
        detail("Preparing Python " + self.cfg["kokoro_python"])
        self._run([uv, "venv", "--allow-existing", "--python", self.cfg["kokoro_python"], self.venv], check)
        detail("Installing Kokoro")
        self._run([uv, "pip", "install", "--python", self.python, *self.cfg["kokoro_packages"]], check)
        shutil.rmtree(self.root / "cache", ignore_errors=True)
        detail("Downloading the voice model")
        url = self.start_voice(wait=120)
        try:
            tts.ContainerEngine(url, fmt="wav", local=True, timeout=900).speak("Ready.", "af_heart")
        finally:
            self.stop_voice()
        (self.venv / ".studyhall-ready").write_text("ok\n")
        return {"size": size_of(self.venv, self.root / "python", self.root / "hf")}

    def remove_kokoro(self):
        self.stop_voice()
        for p in (self.venv, self.root / "python", self.root / "hf", self.root / "cache"):
            shutil.rmtree(p, ignore_errors=True)
        return {"removed": "kokoro"}

    def start_voice(self, wait=60):
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                return self.url
            if not self.python.exists():
                raise tts.TTSError("The Kokoro add-on is not installed (Settings › Add-ons).")
            self.proc = subprocess.Popen([str(self.python), str(SERVER), "--port", "0", "--stop-on-eof"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.PIPE, env=self.env(), text=True, errors="replace", **procs.GROUP)
            ready, lines, port = threading.Event(), [], []

            def pump(p):
                for line in p.stdout:
                    if line.startswith("KOKORO_READY ") and not ready.is_set():
                        port.append(line.split()[1])
                        ready.set()
                    lines.append(line.rstrip())
                    del lines[:-20]
            reader = threading.Thread(target=pump, args=(self.proc,), daemon=True)
            reader.start()
            start, end = time.monotonic(), time.monotonic() + wait
            while not ready.wait(0.1):
                code = self.proc.poll()
                if code is not None or time.monotonic() > end:
                    procs.end_tree(self.proc, force=True)
                    reader.join(2)
                    self.proc = None
                    why = f"exit code {code}" if code is not None else f"no answer after {time.monotonic() - start:.0f} s"
                    raise tts.TTSError(f"The Kokoro voice server did not start ({why}): " + " | ".join(lines[-4:]))
            self.url = f"http://127.0.0.1:{port[0]}/v1"
            return self.url

    def stop_voice(self):
        with self.lock:
            p, self.proc = self.proc, None
        if p is None or p.poll() is not None:
            return
        try:
            p.stdin.close()
        except (OSError, AttributeError):
            pass
        procs.end_tree(p)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            procs.end_tree(p, force=True)

    def voice_cfg(self, cfg, start=True):
        cfg = dict(cfg or {})
        if cfg.get("base_url") or os.environ.get("TTS_BASE_URL") or (cfg.get("provider") or "auto") not in ("auto", "container"):
            return cfg
        if not self.kokoro_installed() or not self.cfg["voice_autostart"]:
            return cfg
        if self.proc is not None and self.proc.poll() is None:
            return {**cfg, "base_url": self.url, "local": True}
        if not start:
            return None
        return {**cfg, "base_url": self.start_voice(), "local": True}


_BY_HOME = {}


def get(settings):
    key = str(settings.home)
    if key not in _BY_HOME:
        _BY_HOME[key] = Addons(settings)
    _BY_HOME[key].settings = settings
    return _BY_HOME[key]
