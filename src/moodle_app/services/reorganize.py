from __future__ import annotations

import json
import os
import re
from pathlib import Path

from ..domain import organization as rules
from ..domain.naming import format_name, name_key
from ..domain.util import safe_name
from . import organization as org

JUNK = {".DS_Store", "Thumbs.db", "desktop.ini"}
TARGETS = ("auto", "week_only", "week_category", "category_week", "moodle", "flat", "existing")
AI_SYSTEM = ("You organise one university module folder. You get the folders the plan already uses and files the rules could not place. "
             "Answer with one JSON object only: each key is a file path exactly as given, each value is its new path relative to the module "
             "folder (folders and file name). Keep the file extension. Reuse the given folders where they fit; create a folder only when "
             "several files share it. Leave out files you are unsure about.")


class Rec:
    def __init__(self, filename, section_no=0, section_name="", activity_name="", cmid=None):
        self.filename, self.section_no, self.section_name, self.activity_name, self.cmid = filename, section_no, section_name, activity_name, cmid


def _options(ctx, options):
    options = options or {}
    files = ctx.settings.files
    layout = str(options.get("layout") or "")
    if layout and layout not in TARGETS:
        raise ValueError("unknown layout")
    return {"layout": layout, "names": options.get("names", True) is not False,
            "mine": bool(options.get("mine", files.get("organize_own", True))),
            "empty": bool(options.get("empty", files.get("organize_remove_empty", True)))}


def _walk(ctx, base):
    out = []
    for top, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if not org._skip_dir(ctx, d) and not os.path.islink(os.path.join(top, d)))
        for name in sorted(files):
            p = Path(top, name)
            if name in JUNK or name.startswith(".") or p.is_symlink():
                continue
            out.append(p.relative_to(ctx.root).as_posix())
    return out


def _under(rel, base):
    return not base or rel == base or rel.startswith(base + "/")


def _scope(course, scope):
    folder = course["folder_rel"]
    if not scope:
        return None
    parts = [str(r).strip("/") for r in scope if isinstance(r, str)]
    if any(_under(folder, r) for r in parts):
        return None
    inside = sorted({r for r in parts if _under(r, folder)})
    if not inside:
        raise ValueError("nothing selected in this module")
    return inside


def _hint(rel, course_rel):
    inner = rel[len(course_rel):].strip("/").split("/")[:-1]
    return " ".join(inner)


def _own_place(ctx, course, value, layout, rel):
    name = rel.rsplit("/", 1)[-1]
    hint = _hint(rel, course["folder_rel"])
    week = rules.week_number(0, hint, name, "", value["week_detection"])
    category, how = rules.classify_category(value["categories"], hint, "", "", name, value["rules"])
    if how == "uncertain":
        category = None
    why = [f"week {week}" if week else "", category or ""]
    if layout == "moodle" or layout in ("week_only", "week_category") and not week or layout in (rules.CATEGORY, "category_week") and not category and not week:
        return None, "Not placed"
    if layout == "flat":
        return course["folder_rel"], "Flat"
    folder = rules.destination(course["folder_rel"], layout, category or value["fallback"], week, None, "", "", value["fallback"],
                               value["week_naming"], value["folder_style"])
    return org._existing(ctx.root, course["folder_rel"], folder), "From the name: " + ", ".join(w for w in why if w)


def plan(ctx, course_id, options=None, scope=None):
    course = org._course(ctx, course_id)
    opts = _options(ctx, options)
    scope = _scope(course, scope)
    within = (lambda rel: any(_under(rel, r) for r in scope)) if scope else (lambda rel: True)
    value, _ = org._course_settings(ctx, course)
    if opts["layout"]:
        value = {**value, "layout": opts["layout"]}
    layout = org._resolved_layout(ctx, course, value)
    base = ctx.root / course["folder_rel"]
    keep_names = not opts["names"]
    folders = [] if not opts["names"] else org._folder_renames(ctx, course, value["folder_style"], None if value["layout"] == "existing" else value["week_naming"])
    folders = [f for f in folders if within(f["from"])]
    remap, reverse = org._remapper(folders)
    records = ctx.files.by_course(course["id"])
    by_rel = {r.rel_path: r for r in records if r.rel_path and r.status in ("downloaded", "update")}
    by_name = {}
    for r in records:
        by_name.setdefault(name_key(r.filename), r)
    explicit = ctx.destinations.all()
    rows, occupied = [], {}
    for rel in _walk(ctx, base):
        if not within(rel):
            continue
        source = remap(rel)
        current = source.rsplit("/", 1)[0]
        name = source.rsplit("/", 1)[-1]
        rec = by_rel.get(rel)
        kind = "moodle" if rec else ""
        if not rec:
            match = by_name.get(name_key(name.rsplit(".", 1)[0])) or by_name.get(name_key(name))
            if match:
                rec, kind = Rec(name, match.section_no, match.sec_name, match.moodle_name, match.cmid), "match"
        if rec is None and not opts["mine"]:
            continue
        placed = True
        if rec is not None and kind == "moodle" and rec.key in explicit:
            folder, why = current, "Your choice"
        elif value["layout"] == "existing" and layout == "flat":
            folder, why = current, "Kept"
        elif rec is not None:
            folder, category, confidence, _ = org._folder_for(ctx, course, rec, value, layout)
            folder = remap(folder)
            if confidence == "uncertain":
                why = "Moodle, uncertain"
            else:
                why = "Moodle" if kind == "moodle" else "Same name on Moodle"
        else:
            kind = "own"
            folder, why = _own_place(ctx, course, value, layout, source)
            if folder is None:
                folder, placed = current, False
            else:
                folder = remap(folder)
        new_name = name if keep_names else format_name(name, value["file_style"], is_file=True)
        new_rel = f"{folder}/{new_name}"
        if new_rel == source and placed:
            continue
        row = {"from": source, "now": rel, "to": new_rel, "name": name, "kind": kind, "why": why, "placed": placed,
               "checked": placed, "collision": False}
        if new_rel != source:
            target, origin = ctx.root / org._unmap(new_rel, reverse), ctx.root / rel
            if (target.exists() or target.is_symlink()) and not (target.exists() and os.path.samefile(target, origin)):
                row["collision"], row["collision_reason"], row["checked"] = True, "Something already has this name there.", False
            occupied.setdefault(new_rel.casefold(), []).append(row)
        rows.append(row)
    for group in occupied.values():
        if len(group) > 1:
            for row in group:
                row["collision"], row["collision_reason"], row["checked"] = True, "Two files would get this path.", False
    moving = {org._unmap(r["from"], reverse) for r in rows if r["checked"] and r["to"].rsplit("/", 1)[0] != r["from"].rsplit("/", 1)[0]}
    empty = [d for d in _emptied(ctx, base, moving) if within(d)] if opts["empty"] else []
    return {"course_id": course["id"], "course": course["fullname"], "folder": course["folder_rel"], "scope": scope or [], "layout": layout,
            "target": value["layout"], "options": opts, "folders": folders, "moves": rows, "empty": empty,
            "unplaced": sum(not r["placed"] for r in rows), "conflicts": sum(r["collision"] for r in [*folders, *rows])}


def _emptied(ctx, base, moving):
    out = []

    def left(d):
        keep = False
        for child in d.iterdir():
            if child.name in JUNK:
                continue
            if child.is_dir() and not child.is_symlink() and not org._skip_dir(ctx, child.name):
                if left(child):
                    keep = True
                continue
            if child.is_dir() or child.is_symlink() or child.relative_to(ctx.root).as_posix() not in moving or child.name.startswith("."):
                keep = True
        if not keep and d != base:
            out.append(d.relative_to(ctx.root).as_posix())
        return keep
    if base.is_dir():
        left(base)
    return sorted(out, key=lambda r: (-r.count("/"), r))


def plan_paths(ctx, rels=None, options=None):
    rels = [str(r).strip("/") for r in rels or [] if isinstance(r, str)]
    courses = [c for c in ctx.courses.all() if c["tracked"] and c["folder_rel"]]
    plans, covered, tidy = [], set(), 0
    for course in sorted(courses, key=lambda c: c["folder_rel"].casefold()):
        folder = course["folder_rel"]
        hits = [r for r in rels if _under(r, folder) or _under(folder, r)]
        if rels and not hits:
            continue
        covered.update(hits)
        out = plan(ctx, course["id"], options, hits or None)
        if out["moves"] or out["folders"] or out["empty"]:
            plans.append(out)
        else:
            tidy += 1
    return {"plans": plans, "tidy": tidy, "outside": [r for r in rels if r not in covered]}


def apply_all(ctx, body, layout_service):
    items = body.get("plans") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError("invalid plan")
    done = []
    try:
        for item in items:
            done.append(apply(ctx, item, layout_service))
    except (ValueError, OSError):
        for d in reversed(done):
            layout_service.undo(d["moved"], d["created"])
        raise
    return {"moved": [m for d in done for m in d["moved"]], "created": sorted({c for d in done for c in d["created"]}),
            "removed": [r for d in done for r in d["removed"]]}


def apply(ctx, body, layout_service):
    if not isinstance(body, dict):
        raise ValueError("invalid plan")
    course = org._course(ctx, body.get("course_id"))
    fresh = plan(ctx, course["id"], body.get("options"), body.get("scope"))
    wanted = sorted((r["from"], r["to"]) for r in fresh["folders"] if not r["collision"])
    sent = sorted((str(r.get("from")), str(r.get("to"))) for r in body.get("folders") or [])
    if sent != wanted:
        raise ValueError("the folders changed since the plan; make a fresh plan")
    root = course["folder_rel"].rstrip("/") + "/"
    known = {r["from"] for r in fresh["moves"]}
    _, reverse = org._remapper([f for f in fresh["folders"] if not f["collision"]])

    def real(old):
        if not old.startswith(root) or ".." in old.split("/"):
            return False
        p = ctx.root / org._unmap(old, reverse)
        return p.is_file() and not p.is_symlink()
    clean, seen = [], set()
    for move in body.get("moves") or []:
        if not isinstance(move, dict) or not move.get("checked", True):
            continue
        old, new = str(move.get("from", "")), str(move.get("to", "")).strip()
        if old not in known and not real(old):
            raise ValueError("a file changed since the plan; make a fresh plan")
        if not new.startswith(root) or ".." in new.split("/"):
            raise ValueError("files must stay inside the module folder")
        for part in new[len(root):].split("/"):
            if not part or safe_name(part) != part:
                raise ValueError(f"not a valid name: {part or '(empty)'}")
        if new.casefold() in seen:
            raise ValueError("two files would get the same path")
        seen.add(new.casefold())
        if new != old:
            clean.append({"from": old, "to": new})
    done = layout_service.rename_dirs([{"from": a, "to": b} for a, b in wanted]) if wanted else {"moved": [], "created": []}
    try:
        files = layout_service.move_plan(clean, explicit=False) if clean else {"moved": [], "created": []}
    except (ValueError, OSError) as error:
        layout_service.undo(done["moved"], done["created"])
        raise ValueError(str(error)) from error
    removed = []
    allowed = set(fresh["empty"])
    for rel in sorted(body.get("empty") or [], key=lambda r: -str(r).count("/")):
        if rel not in allowed:
            continue
        try:
            layout_service.rmdir(rel)
            removed.append(rel)
        except (ValueError, OSError):
            pass
    return {"moved": [*done["moved"], *files["moved"]], "created": sorted({*done["created"], *files["created"]}), "removed": removed}


def _clean_answer(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("the model did not answer with a list of paths")
    try:
        data = json.loads(m.group())
    except ValueError as error:
        raise ValueError("the model's answer was not valid JSON") from error
    return data if isinstance(data, dict) else {}


def suggest(ctx, ai, course_id, rels, options=None, scope=None):
    course = org._course(ctx, course_id)
    base = course["folder_rel"].rstrip("/")
    current = plan(ctx, course["id"], options, scope)
    open_rows = {r["from"]: r for r in current["moves"] if not r["placed"]}
    asked = [r for r in (rels or []) if r in open_rows][:200]
    if not asked:
        raise ValueError("no files left to place")
    folders = sorted({r["to"].rsplit("/", 1)[0][len(base):].strip("/") for r in current["moves"] if r["placed"]} - {""})
    existing = sorted({str(p.relative_to(ctx.root / base).as_posix()) for p in (ctx.root / base).rglob("*")
                       if p.is_dir() and not any(org._skip_dir(ctx, part) for part in p.relative_to(ctx.root / base).parts)})
    short = [r[len(base) + 1:] for r in asked]
    prompt = (f"Module: {course['fullname']}\nLayout: {current['layout']}\n\nFolders in the plan:\n" + "\n".join(sorted(set(folders) | set(existing)) or ["(none)"])
              + "\n\nFiles to place:\n" + "\n".join(short))
    p = ai.provider("ask", cached=False)
    if p.limit_problem():
        raise ValueError(p.limit_problem())
    res = p.complete(AI_SYSTEM, prompt, 4000)
    ai._save(p.limits)
    answer = _clean_answer(res.text)
    out = {}
    for path, new in answer.items():
        if path not in short or not isinstance(new, str):
            continue
        parts = [x for x in new.strip().strip("/").split("/") if x]
        if not parts or any(x in (".", "..") or safe_name(x) != x for x in parts):
            continue
        if Path(parts[-1]).suffix.lower() != Path(path).suffix.lower():
            continue
        out[f"{base}/{path}"] = "/".join([base, *parts])
    return {"paths": out, "asked": len(asked), "target": ai.describe(p, "ask")}
