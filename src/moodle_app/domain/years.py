
from __future__ import annotations

import re
import time
from pathlib import Path

YEAR_DIR = re.compile(r"^(y|yr|year)([\s_\-]*)0*(\d{1,2})$", re.I)
CODE_LEVEL = re.compile(r"[A-Z]{3,5}\.?(\d)\d{2}(?!\d)")


def _visible(d: Path) -> bool:
    return d.is_dir() and not d.is_symlink() and not d.name.startswith((".", "_"))


def year_dirs(root: Path) -> dict:

    out = {}
    if root.is_dir():
        for d in sorted(root.iterdir()):
            m = YEAR_DIR.match(d.name)
            if m and _visible(d):
                out.setdefault(int(m.group(3)), d)
    return out


def module_dirs(root: Path) -> list:

    out = []
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        if not _visible(d):
            continue
        if YEAR_DIR.match(d.name):
            out += [f"{d.name}/{k.name}" for k in sorted(d.iterdir()) if _visible(k)]
        else:
            out.append(d.name)
    return out


def year_name(existing, n: int) -> str:

    for name in existing:
        m = YEAR_DIR.match(name)
        if m:
            return f"{m.group(1)}{m.group(2)}{n}"
    return f"Y{n}"


def year_folder(root: Path, n: int) -> str:
    have = year_dirs(root)
    return have[n].name if n in have else year_name([d.name for d in have.values()], n)


def academic_year(ts) -> int:
    t = time.gmtime(ts)
    return t.tm_year if t.tm_mon >= 8 else t.tm_year - 1


def year_of(course, first_academic_year=None):

    text = f"{course.get('shortname') or ''} {course.get('fullname') or ''}".upper()
    m = CODE_LEVEL.search(text)
    if m and 1 <= int(m.group(1)) <= 9:
        return int(m.group(1))
    start = course.get("startdate") or 0
    if start and first_academic_year:
        n = academic_year(start) - first_academic_year + 1
        return n if 1 <= n <= 9 else None
    return None
