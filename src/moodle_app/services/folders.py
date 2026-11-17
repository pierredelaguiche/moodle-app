"""Folder picker: list the sub-folders of a folder, so a path can be chosen by clicking instead of typed.

A browser page cannot open the system's folder dialog and get a real path back, so the app lists folders itself. It
lists names of folders only (never files or contents), and only inside its roots:
  - MOODLE_APP_BROWSE_ROOTS (paths separated by os.pathsep), when set;
  - in the container image (MOODLE_APP_CONTAINER): /study and /projects, the folders compose mounts, since nothing
    else there is a folder of yours;
  - otherwise your home folder (and /Volumes on macOS, for external drives).
Hidden folders and symbolic links are left out, so a link cannot lead the listing outside its roots.

In the container the roots are named after the folders on your computer they stand for (compose passes their paths as
MOODLE_APP_STUDY_HOST and MOODLE_APP_PROJECTS_HOST), and every listing says where it is on your computer (`host`):
`/study/Y1` alone does not tell you it is `~/Desktop/Work/Uni …/Y1`."""
from __future__ import annotations

import os
import sys
from pathlib import Path

MAX_DIRS = 1000


def roots():
    """The folders the picker starts from and may not leave, as resolved paths that exist."""
    if os.environ.get("MOODLE_APP_BROWSE_ROOTS"):
        found = [Path(p).expanduser() for p in os.environ["MOODLE_APP_BROWSE_ROOTS"].split(os.pathsep) if p.strip()]
    elif os.environ.get("MOODLE_APP_CONTAINER"):
        found = [Path("/study"), Path("/projects")]
    else:
        found = [Path.home()] + ([Path("/Volumes")] if sys.platform == "darwin" else [])
    return [p.resolve() for p in found if p.is_dir()]


def _hosts():
    """{container root: the path on your computer it is mounted from}, for the roots compose names."""
    if not os.environ.get("MOODLE_APP_CONTAINER"):
        return {}
    pairs = (("/study", "MOODLE_APP_STUDY_HOST"), ("/projects", "MOODLE_APP_PROJECTS_HOST"))
    return {Path(c).resolve(): os.environ[e] for c, e in pairs if os.environ.get(e)}


def _on_host(p, hosts):
    """Where a container path is on your computer, or None outside the container (there the path is the real one)."""
    for root, host in hosts.items():
        if p == root or root in p.parents:
            return host.rstrip("/") + ("/" + p.relative_to(root).as_posix() if p != root else "")
    return None


def browse(path=None):
    """{path, parent, dirs: [{name, path}], truncated}. No path: the roots themselves (parent None).
    Raises ValueError for a path that is relative, outside the roots, not a folder, or not readable."""
    rs, hosts = roots(), _hosts()
    if not path:
        named = {Path("/study").resolve(): "study folder", Path("/projects").resolve(): "projects"}
        return {"path": None, "parent": None, "host": None, "truncated": False,
                "dirs": [{"name": f"{Path(hosts[r]).name} ({named.get(r, r.name)})" if r in hosts else str(r), "path": str(r)} for r in rs]}
    p = Path(str(path)).expanduser()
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
