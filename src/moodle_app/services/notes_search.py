from __future__ import annotations

import os
import re
from pathlib import Path

NOTE_SUFFIXES = {".md", ".markdown", ".tex", ".txt"}
MAX_QUERY = 200
MAX_FILES = 5000
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_RESULTS = 100


def search_notes(root, modules, output_dir, query, module=None):
    query = " ".join(str(query or "").split())
    if not query:
        raise ValueError("enter a word or phrase to search")
    if len(query) > MAX_QUERY:
        raise ValueError(f"search is limited to {MAX_QUERY} characters")
    if module and module != "*":
        if module not in modules:
            raise ValueError("pick a course")
        modules = [module]

    terms = [re.compile(re.escape(term), re.IGNORECASE) for term in query.split()]
    results, scanned, total = [], 0, 0
    root = Path(root).resolve()
    for name in modules:
        course = (root / name).resolve()
        if root not in course.parents:
            raise ValueError("course folder is outside the study folder")
        notes_root = course / output_dir
        if notes_root.is_symlink() or not notes_root.is_dir():
            continue
        for current, dirs, files in os.walk(notes_root, followlinks=False):
            current_path = Path(current)
            dirs[:] = [d for d in dirs if not d.startswith((".", "_")) and d.lower() != "audio"
                       and not (current_path / d).is_symlink()]
            for filename in files:
                path = current_path / filename
                if path.suffix.lower() not in NOTE_SUFFIXES or filename.startswith(".") or filename.endswith(".bak") or path.is_symlink():
                    continue
                scanned += 1
                if scanned > MAX_FILES:
                    raise ValueError(f"more than {MAX_FILES} notes found; narrow the course filter")
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                matches = [pattern.search(text) for pattern in terms]
                if any(match is None for match in matches):
                    continue
                total += 1
                start = min(match.start() for match in matches if match)
                snippet = " ".join(text[max(0, start - 90):start + 180].split())
                if start > 90:
                    snippet = "… " + snippet
                if start + 180 < len(text):
                    snippet += " …"
                results.append({
                    "module": name,
                    "name": path.name,
                    "rel": path.relative_to(root).as_posix(),
                    "snippet": snippet,
                })
    results.sort(key=lambda result: (result["module"].casefold(), result["rel"].casefold()))
    return {"results": results[:MAX_RESULTS], "total": total, "truncated": total > MAX_RESULTS}
