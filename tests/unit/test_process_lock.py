from __future__ import annotations

import multiprocessing
import os
import time

from moodle_app.process_lock import process_lock


def _hold_lock(home, ready, release):
    with process_lock(home, timeout=5):
        ready.set()
        release.wait(5)


def test_cross_process_lock_serializes(tmp_path):
    ready = multiprocessing.Event()
    release = multiprocessing.Event()
    proc = multiprocessing.Process(target=_hold_lock, args=(tmp_path, ready, release))
    proc.start()
    assert ready.wait(3)
    started = time.monotonic()
    try:
        with process_lock(tmp_path, timeout=0.15):
            raise AssertionError("second process should be blocked")
    except TimeoutError:
        assert time.monotonic() - started >= 0.12
    finally:
        release.set()
        proc.join(5)


def _lease(home, realm, age):
    import json, time
    (home / "moodle-app.writer").write_text(json.dumps({"realm": realm, "pid": 1, "beat": time.time() - age}))


def test_writer_lease_refuses_a_live_writer_on_the_other_side(tmp_path, monkeypatch):
    import pytest
    from moodle_app import process_lock as pl
    monkeypatch.delenv("MOODLE_APP_CONTAINER", raising=False)
    _lease(tmp_path, "container", 2)
    with pytest.raises(pl.WriterBusy, match="already running in Docker"):
        pl.hold_writer(tmp_path)
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")
    _lease(tmp_path, "native:laptop", 2)
    with pytest.raises(pl.WriterBusy, match="on this computer"):
        pl.hold_writer(tmp_path)


def test_writer_lease_allows_same_side_and_stale_leases_and_cleans_up(tmp_path, monkeypatch):
    import json
    from moodle_app import process_lock as pl
    monkeypatch.delenv("MOODLE_APP_CONTAINER", raising=False)
    _lease(tmp_path, "container", pl.FRESH + 5)
    release = pl.hold_writer(tmp_path)
    data = json.loads((tmp_path / "moodle-app.writer").read_text())
    assert data["realm"] == pl.realm() and data["pid"] == os.getpid()
    assert pl.hold_writer(tmp_path) is release
    release()
    assert not (tmp_path / "moodle-app.writer").exists()
    _lease(tmp_path, pl.realm(), 1)
    pl.hold_writer(tmp_path)()
