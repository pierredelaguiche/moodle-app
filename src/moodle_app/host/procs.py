from __future__ import annotations

import os
import signal
import subprocess

GROUP = {"start_new_session": True} if os.name != "nt" else {}


def end_tree(proc, force=False):
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        else:
            os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def run(cmd, input=None, timeout=None, stdin=None, **kw):
    kw.setdefault("stdout", subprocess.PIPE)
    kw.setdefault("stderr", subprocess.PIPE)
    stdin = subprocess.PIPE if input is not None else stdin
    with subprocess.Popen(cmd, stdin=stdin, **GROUP, **kw) as proc:
        try:
            out, err = proc.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            end_tree(proc, force=True)
            proc.communicate()
            raise
        except BaseException:
            end_tree(proc, force=True)
            raise
        return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
