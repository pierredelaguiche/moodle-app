
from __future__ import annotations

import os
import sys
from pathlib import Path

from ..config import to_container

MAX_DIRS = 1000


def roots():

    if os.environ.get("MOODLE_APP_BROWSE_ROOTS"):
        found = [Path(p).expanduser() for p in os.environ["MOODLE_APP_BROWSE_ROOTS"].split(os.pathsep) if p.strip()]
    elif os.environ.get("MOODLE_APP_CONTAINER"):
        found = [Path("/host"), Path("/study"), Path("/projects")]
    else:
        found = [Path.home()] + ([Path("/Volumes")] if sys.platform == "darwin" else [])
    return [p.resolve() for p in found if p.is_dir()]


def _hosts():

    if not os.environ.get("MOODLE_APP_CONTAINER"):
        return {}
    pairs = (("/host", "MOODLE_APP_HOME_HOST"), ("/study", "MOODLE_APP_STUDY_HOST"), ("/projects", "MOODLE_APP_PROJECTS_HOST"))
    return {Path(c).resolve(): os.environ[e] for c, e in pairs if os.environ.get(e)}


def _on_host(p, hosts):

    for root, host in hosts.items():
        if p == root or root in p.parents:
            return host.rstrip("/") + ("/" + p.relative_to(root).as_posix() if p != root else "")
    return None


def browse(path=None):

    rs, hosts = roots(), _hosts()
    if not path:
        named = {Path("/host").resolve(): "home", Path("/study").resolve(): "study folder", Path("/projects").resolve(): "projects"}
        return {"path": None, "parent": None, "host": None, "truncated": False,
                "dirs": [{"name": f"{Path(hosts[r]).name} ({named.get(r, r.name)})" if r in hosts else str(r), "path": str(r)} for r in rs]}
    p = to_container(str(path))
    if not p.is_absolute():
        raise ValueError("give a full path, starting with /")
    p = p.resolve()
    if not any(p == r or r in p.parents for r in rs):
        raise ValueError("outside the folders this app may list: " + ", ".join(map(str, rs)))
    if not p.is_dir():
        raise ValueError("that folder does not exist")
    try:
        names = sorted((e.name for e in os.scandir(p) if not e.name.startswith(".") and e.is_dir(follow_symlinks=False)), key=str.lower)
    except PermissionError:
        raise ValueError("this app may not read that folder (on macOS: System Settings › Privacy & Security › Files and Folders)")
    return {"path": str(p), "parent": None if p in rs else str(p.parent), "host": _on_host(p, hosts),
            "dirs": [{"name": n, "path": str(p / n)} for n in names[:MAX_DIRS]], "truncated": len(names) > MAX_DIRS}
