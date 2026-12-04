import json
import os
import signal
import socket
import subprocess
import sys
import urllib.request


def test_serve_reports_its_address_on_one_line_and_stops_on_sigterm(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("STUDYHALL_", "MOODLE_APP_"))}
    env.update(STUDYHALL_HOME=str(tmp_path / "home"), PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, "-m", "studyhall", "serve", "--open", "none", "--port", str(port)],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        ready = None
        for line in p.stdout:
            if line.startswith("STUDYHALL_READY "):
                ready = json.loads(line.split(" ", 1)[1])
                break
        assert ready and ready["port"] == port and ready["owned"] is True and ready["url"].startswith(f"http://127.0.0.1:{port}/?t=")
        with urllib.request.urlopen(ready["url"], timeout=10) as r:
            assert r.status == 200
    finally:
        if os.name == "nt":
            p.terminate()
        else:
            p.send_signal(signal.SIGTERM)
        p.wait(timeout=20)


def test_serve_stops_when_its_parent_closes_stdin(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("STUDYHALL_", "MOODLE_APP_"))}
    env.update(STUDYHALL_HOME=str(tmp_path / "home"), PYTHONUNBUFFERED="1", STUDYHALL_STOP_ON_EOF="1")
    p = subprocess.Popen([sys.executable, "-m", "studyhall", "serve", "--open", "none", "--port", str(port)],
                         env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        ready = next(json.loads(line.split(" ", 1)[1]) for line in p.stdout if line.startswith("STUDYHALL_READY "))
        assert ready["owned"] is True and ready["port"] == port
        p.stdin.close()
        assert p.wait(timeout=20) == 0
    finally:
        if p.poll() is None:
            p.kill()
