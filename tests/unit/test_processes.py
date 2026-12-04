import os
import signal
import subprocess
import sys
import time

import pytest

from studyhall.services import addons

PARENT = """
import subprocess, sys, time
p = subprocess.Popen([sys.executable, sys.argv[1], "--port", "0", "--stop-on-eof"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     text=True, start_new_session=True)
line = p.stdout.readline()
print(p.pid, line.split()[1], flush=True)
time.sleep(60)
"""


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    except OSError:
        return True
    return bool(out) and not out.startswith("Z")


def wait_gone(pid, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not alive(pid):
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
def test_the_voice_server_exits_when_the_app_that_started_it_is_killed():
    parent = subprocess.Popen([sys.executable, "-c", PARENT, str(addons.SERVER)], stdout=subprocess.PIPE, text=True)
    pid, port = parent.stdout.readline().split()
    child = int(pid)
    try:
        assert int(port) > 0 and alive(child)
        os.kill(parent.pid, signal.SIGKILL)
        parent.wait(5)
        assert wait_gone(child), "voice server outlived the app"
    finally:
        if alive(child):
            os.kill(child, signal.SIGKILL)


def test_without_the_flag_the_voice_server_ignores_its_input():
    p = subprocess.Popen([sys.executable, str(addons.SERVER), "--port", "0"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().startswith("KOKORO_READY ")
        time.sleep(0.5)
        assert p.poll() is None
    finally:
        p.kill()
        p.wait(5)


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(home, port):
    env = {**os.environ, "STUDYHALL_DESKTOP": "1", "STUDYHALL_STOP_ON_EOF": "1", "PYTHONUNBUFFERED": "1",
           "PYTHONPATH": str(addons.SERVER.parents[2])}
    env.pop("STUDYHALL_STUDY", None)
    p = subprocess.Popen([sys.executable, "-m", "studyhall", "--home", str(home), "serve", "--port", str(port), "--open", "none"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
    end = time.monotonic() + 30
    for line in p.stdout:
        if line.startswith("STUDYHALL_READY "):
            import json
            return p, json.loads(line.split(" ", 1)[1])
        if time.monotonic() > end:
            break
    p.kill()
    raise AssertionError("no STUDYHALL_READY line")


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
def test_a_second_launch_joins_the_running_app_and_every_stop_leaves_no_process(tmp_path):
    home, port = tmp_path / "home", free_port()
    first, ready = serve(home, port)
    try:
        assert ready["owned"] is True and ready["port"] == port
        second, joined = serve(home, port)
        assert joined["owned"] is False and joined["url"] == ready["url"]
        assert second.wait(10) == 0
        first.stdin.close()
        assert first.wait(15) == 0
    finally:
        if first.poll() is None:
            os.killpg(first.pid, signal.SIGKILL)
    third, ready = serve(home, port)
    try:
        assert ready["owned"] is True
        os.killpg(third.pid, signal.SIGTERM)
        assert third.wait(15) == 0
    finally:
        if third.poll() is None:
            os.killpg(third.pid, signal.SIGKILL)
