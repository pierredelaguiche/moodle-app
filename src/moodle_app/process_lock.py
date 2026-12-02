from __future__ import annotations

import atexit
import contextlib
import json
import os
import platform
import threading
import time
from pathlib import Path


@contextlib.contextmanager
def process_lock(home: Path, name: str = "moodle-app.lock", timeout: float = 30.0):
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / name
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
    deadline = time.monotonic() + timeout
    locked = False
    try:
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Could not obtain shared app lock: {path}")
                    time.sleep(0.05)
        else:
            import fcntl

            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Could not obtain shared app lock: {path}")
                    time.sleep(0.05)
        yield
    finally:
        try:
            if locked:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


LEASE = "moodle-app.writer"
FRESH = 20.0
BEAT = 5.0
_held = {}


class WriterBusy(RuntimeError):
    pass


def realm():
    if os.environ.get("MOODLE_APP_CONTAINER"):
        return "container"
    return "native:" + platform.node()


def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _foreign(path, mine):
    data = _read(path)
    if not data or data.get("realm") == mine:
        return None
    try:
        age = time.time() - float(data.get("beat", 0))
    except (TypeError, ValueError):
        return None
    return (data, age) if age < FRESH else None


def _busy(data, age):
    where = "in Docker" if data.get("realm") == "container" else (
        "on this computer" if os.environ.get("MOODLE_APP_CONTAINER") else "on another computer or container")
    return WriterBusy(f"Moodle App is already running {where} with this data folder (seen {age:.0f} s ago). "
                      "Running both at once can corrupt its database: stop the other one, then try again.")


def hold_writer(home):
    home = Path(home)
    if str(home) in _held:
        return _held[str(home)]
    home.mkdir(parents=True, exist_ok=True)
    path, mine = home / LEASE, realm()
    found = _foreign(path, mine)
    if found:
        raise _busy(*found)
    me = {"realm": mine, "pid": os.getpid(), "started": time.time()}

    def write():
        tmp = path.with_name(f"{LEASE}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({**me, "beat": time.time()}), encoding="utf-8")
        os.replace(tmp, path)

    write()
    time.sleep(0.3)
    current = _read(path) or {}
    if current.get("realm") not in (None, mine):
        raise _busy(current, 0)
    stop = threading.Event()

    def beat():
        while not stop.wait(BEAT):
            try:
                if not _foreign(path, mine):
                    write()
            except OSError:
                pass

    thread = threading.Thread(target=beat, name="writer-lease", daemon=True)
    thread.start()

    def release():
        stop.set()
        data = _read(path) or {}
        if data.get("realm") == mine and data.get("pid") == os.getpid():
            with contextlib.suppress(OSError):
                path.unlink()
        _held.pop(str(home), None)

    atexit.register(release)
    _held[str(home)] = release
    return release
