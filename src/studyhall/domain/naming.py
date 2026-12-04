from __future__ import annotations

import re

from .util import safe_name

_SPLIT = re.compile(r"[\s_\-]+|(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_EXT = re.compile(r"\.[A-Za-z0-9]{1,6}$")


def words(text):
    return [w for w in _SPLIT.split(text or "") if w]


def _cap(word):
    return word[:1].upper() + word[1:]


def _join(parts, style):
    if style == "title":
        return " ".join(_cap(w) for w in parts)
    if style == "lower":
        return " ".join(w.lower() for w in parts)
    if style == "snake":
        return "_".join(w.lower() for w in parts)
    if style == "snake_title":
        return "_".join(_cap(w) for w in parts)
    if style == "kebab":
        return "-".join(w.lower() for w in parts)
    if style == "pascal":
        return "".join(_cap(w) for w in parts)
    if style == "camel":
        return "".join([parts[0].lower(), *(_cap(w) for w in parts[1:])]) if parts else ""
    raise ValueError(f"unknown name style: {style}")


def format_name(name, style="keep", is_file=False):
    if not style or style == "keep" or not name or name.startswith((".", "_")):
        return name
    ext = ""
    stem = name
    if is_file:
        m = _EXT.search(name)
        if m and m.start() > 0:
            stem, ext = name[:m.start()], m.group().lower()
    parts = words(stem)
    out = _join(parts, style) if parts else ""
    return safe_name(out + ext) if out else name


def name_key(name):
    return "_".join(w.lower() for w in words(name))
