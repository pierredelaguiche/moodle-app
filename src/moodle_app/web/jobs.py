
from __future__ import annotations

import secrets
import sys
import threading
import time

from ..services.context import Cancelled

USER, BACKGROUND = 0, 1
KEEP = 12
LOG_CAP = 4000

_local = threading.local()


class Yielded(Cancelled):
    pass


def current():

    return getattr(_local, "job", None)


def check():

    j = current()
    if j is not None:
        j.check()


def progress(done, total):
    j = current()
    if j is not None:
        j.progress(done, total)


def detail(text):

    j = current()
    if j is not None:
        j.detail = str(text)[:120]


def bound(fn):

    job = current()

    def run(*a, **kw):
        _local.job = job
        try:
            return fn(*a, **kw)
        finally:
            _local.job = None
    return run


class _Router:


    def __init__(self):
        self.real, self.n, self.lock = None, 0, threading.Lock()

    def install(self):
        with self.lock:
            if self.n == 0:
                self.real, sys.stdout = sys.stdout, self
            self.n += 1

    def uninstall(self):
        with self.lock:
            self.n -= 1
            if self.n == 0:
                if sys.stdout is self:
                    sys.stdout = self.real
                self.real = None

    def write(self, text):
        j = current()
        if j is not None:
            return j.write(text)
        return (self.real or sys.__stdout__).write(text)

    def flush(self):
        r = self.real or sys.__stdout__
        if r is not None:
            r.flush()

    def __getattr__(self, name):
        return getattr(self.real or sys.__stdout__, name)


_router = _Router()


class Job:
    def __init__(self, name, fn, title="", priority=USER):
        self.id, self.name, self.title, self.priority, self.fn = secrets.token_hex(4), name, title or name, priority, fn
        self.log, self.state, self.error = [], "queued", None
        self.created, self.started, self.finished = time.time(), None, None
        self.done, self.total, self.detail = 0, 0, ""
        self._cancel, self._over, self._yield = threading.Event(), threading.Event(), threading.Event()

    @property
    def running(self):
        return self.state in ("queued", "running")

    def write(self, text):
        for line in str(text).splitlines():
            if line.strip() and len(self.log) < LOG_CAP:
                self.log.append(line.rstrip())
        return len(text)

    def flush(self):
        pass

    def check(self):
        if self._cancel.is_set():
            raise Cancelled()
        if self._yield.is_set():
            raise Yielded()

    def progress(self, done, total):
        self.done, self.total = int(done), int(total)

    def wait(self, timeout=None):
        return self._over.wait(timeout)

    def info(self):
        return {"id": self.id, "n": getattr(self, "seq", 0), "name": self.name, "title": self.title, "state": self.state, "error": self.error,
                "done": self.done, "total": self.total, "detail": self.detail, "created": self.created, "started": self.started,
                "finished": self.finished, "lines": len(self.log), "last": self.log[-1] if self.log else "",
                "cancelling": self._cancel.is_set() and self.state == "running"}


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.all, self.queue, self.active, self.closing, self._seq = [], [], None, False, 0


    def submit(self, name, fn, title="", priority=USER, coalesce=False):

        with self.lock:
            if self.closing:
                raise RuntimeError("the app is stopping")
            if coalesce:
                same = next((j for j in self.all if j.name == name and j.running and not j._cancel.is_set()), None)
                if same is not None:
                    return same
            job = Job(name, fn, title, priority)
            self._seq += 1
            job.seq = self._seq
            self.all.append(job)
            over = [j for j in self.all if not j.running]
            for old in over[:-KEEP]:
                self.all.remove(old)
            self.queue.append(job)
            self.queue.sort(key=lambda j: (j.priority, j.seq))
            a = self.active
            if priority == USER and a is not None and a.priority == BACKGROUND and not a._cancel.is_set():
                a._yield.set()
            self._pump()
        return job

    def _pump(self):
        if self.active is None and self.queue and not self.closing:
            job = self.active = self.queue.pop(0)
            job.state, job.started = "running", time.time()
            threading.Thread(target=self._run, args=(job,), daemon=True, name=f"job-{job.name}").start()

    def _run(self, job):
        _local.job = job
        _router.install()
        again = False
        try:
            job.check()
            job.fn()
            job.state = "done"
        except Yielded:
            again = True
        except Cancelled:
            job.state = "cancelled"
            job.log.append("Cancelled.")
        except Exception as e:
            job.state, job.error = "failed", str(e) or type(e).__name__
            job.log.append(f"! {job.error}")
        finally:
            _local.job = None
            _router.uninstall()
            with self.lock:
                self.active = None
                if again and not self.closing and not job._cancel.is_set():
                    job._yield.clear()
                    job.state, job.started, job.done, job.total, job.detail = "queued", None, 0, 0, ""
                    job.log.append("Paused so your action could start first; it starts again after it.")
                    self.queue.append(job)
                    self.queue.sort(key=lambda j: (j.priority, j.seq))
                else:
                    if again:
                        job.state = "cancelled"
                        job.log.append("Cancelled.")
                    job.finished = time.time()
                    again = False
                self._pump()
            if not again:
                job._over.set()


    def get(self, job_id):
        with self.lock:
            return next((j for j in self.all if j.id == job_id), None)

    def latest(self):
        with self.lock:
            return self.all[-1] if self.all else None

    def list(self):
        with self.lock:
            return [j.info() for j in self.all]

    def busy(self, name=None):
        with self.lock:
            return any(j.running and (name is None or j.name == name) for j in self.all)


    def cancel(self, job_id):

        with self.lock:
            job = next((j for j in self.all if j.id == job_id), None)
            if job is None or not job.running:
                return False
            job._cancel.set()
            if job in self.queue:
                self.queue.remove(job)
                job.state, job.finished = "cancelled", time.time()
                job.log.append("Cancelled before it started.")
                job._over.set()
        return True

    def shutdown(self, timeout=8.0):

        with self.lock:
            self.closing = True
            waiting, running = list(self.queue), self.active
            self.queue.clear()
            for j in waiting:
                j._cancel.set()
                j.state, j.finished = "cancelled", time.time()
                j._over.set()
            if running is not None:
                running._cancel.set()
        return running is None or running.wait(timeout)
