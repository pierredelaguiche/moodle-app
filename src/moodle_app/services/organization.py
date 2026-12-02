from __future__ import annotations

import os
import re
from pathlib import Path

from .. import config
from ..domain import organization as rules
from ..domain.classify import classify
from ..domain.naming import format_name, name_key
from ..domain.util import safe_name
from ..domain.weeks import WEEK_DIR, week_dirs


def _global(settings):
    value = settings.organization
    return {
        "layout": value.get("layout", "auto"),
        "categories": settings.categories,
        "rules": value.get("rules", []),
        "fallback": value.get("fallback", rules.DEFAULT_FALLBACK),
        "week_detection": value.get("week_detection", "automatic"),
        "week_naming": value.get("week_naming", "Week NN"),
        "folder_style": value.get("folder_style", "keep"),
        "file_style": value.get("file_style", "keep"),
    }


def _validate_categories(value):
    if not isinstance(value, dict):
        raise ValueError("Categories must be a list of names and keywords.")
    out = {}
    seen = set()
    for raw_name, raw_words in value.items():
        name = str(raw_name).strip()
        if name != "." and (not name or safe_name(name) != name or name.startswith(".") or len(name) > 120):
            raise ValueError(f"'{name}' is not a usable category name.")
        if name.casefold() in seen:
            raise ValueError(f"Category '{name}' is listed more than once.")
        seen.add(name.casefold())
        if not isinstance(raw_words, list) or any(not isinstance(word, str) for word in raw_words):
            raise ValueError(f"Keywords for '{name}' must be a list of words.")
        out[name] = list(dict.fromkeys(word.strip() for word in raw_words if word.strip()))
    if not out:
        raise ValueError("Keep at least one category.")
    return out


def _validate_rules(value, categories):
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("Rules must be a list of at most 100 entries.")
    out = []
    for i, raw in enumerate(value, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"Rule {i} must be an object.")
        unknown = set(raw) - {"section", "activity_type", "filename", "category", "layout"}
        if unknown:
            raise ValueError(f"Rule {i} has unknown fields: {', '.join(sorted(unknown))}.")
        row = {key: str(raw.get(key, "")).strip() for key in ("section", "activity_type", "filename", "category", "layout")}
        if not any(row[key] for key in ("section", "activity_type", "filename")):
            raise ValueError(f"Rule {i} needs a section, activity type, or filename pattern.")
        if not row["category"] and not row["layout"]:
            raise ValueError(f"Rule {i} needs a category or layout.")
        if row["category"] and row["category"] not in categories:
            raise ValueError(f"Rule {i} uses unknown category '{row['category']}'.")
        if row["layout"] and row["layout"] not in rules.LAYOUTS:
            raise ValueError(f"Rule {i} uses an unknown layout.")
        if "/" in row["filename"] or "\\" in row["filename"]:
            raise ValueError(f"Rule {i} filename patterns must match a name, not a path.")
        out.append({key: value for key, value in row.items() if value})
    return out


def _validate_value(value, inherited):
    if not isinstance(value, dict):
        raise ValueError("Organization settings must be an object.")
    allowed = {"layout", "categories", "rules", "fallback", "week_detection", "week_naming", "folder_style", "file_style"}
    unknown = set(value) - allowed
    if unknown:
        raise ValueError("Unknown organization settings: " + ", ".join(sorted(unknown)))
    out = dict(inherited)
    if "categories" in value:
        out["categories"] = _validate_categories(value["categories"])
    if "layout" in value and value["layout"] not in rules.LAYOUTS:
        raise ValueError("Choose one of the listed folder layouts.")
    if "week_detection" in value and value["week_detection"] not in ("automatic", "section_index", "off"):
        raise ValueError("Choose a supported week detection option.")
    if "week_naming" in value and value["week_naming"] not in ("Week NN", "Week N"):
        raise ValueError("Choose Week NN or Week N.")
    styles = {key for key, _ in config.NAME_STYLES}
    if any(key in value and value[key] not in styles for key in ("folder_style", "file_style")):
        raise ValueError("Choose one of the listed name styles.")
    if "fallback" in value:
        fallback = str(value["fallback"]).strip()
        if not fallback or safe_name(fallback) != fallback or fallback.startswith("."):
            raise ValueError("The catch-all folder must be a plain folder name.")
        out["fallback"] = fallback
    out.update({key: value[key] for key in ("layout", "week_detection", "week_naming", "folder_style", "file_style") if key in value})
    if "rules" in value:
        out["rules"] = _validate_rules(value["rules"], out["categories"])
    return out


def read(ctx):
    global_values = _global(ctx.settings)
    courses = []
    for course in ctx.courses.tracked():
        folder = ctx.root / course["folder_rel"]
        files = ctx.files.by_course(course["id"])
        activities = {item["cmid"]: item["modname"] for item in
                      (ctx.structure.activity(rec.cmid) for rec in files) if item is not None}
        categories = {
            rules.classify_category(global_values["categories"], rec.sec_name,
                                    activities.get(rec.cmid, ""), rec.moodle_name, rec.filename,
                                    global_values["rules"])[0]
            for rec in files
        }
        section_names = [row["name"] for row in ctx.structure.sections(course["id"])]
        children = list(folder.iterdir()) if folder.is_dir() else []
        suggestion = rules.infer_layout(section_names, children, categories)
        override = ctx.course_organization.get(course["id"]) or {}
        effective = {**global_values, **override}
        effective["categories"] = {**global_values["categories"], **override.get("categories", {})}
        effective["rules"] = [*override.get("rules", []), *global_values["rules"]]
        selected = effective["layout"]
        if selected in ("auto", "existing"):
            selected = rules.existing_layout(children) or (rules.CATEGORY if selected == "auto" else "flat")
        courses.append({
            "id": course["id"],
            "name": course["fullname"],
            "short": course["shortname"],
            "folder": course["folder_rel"],
            "suggestion": suggestion,
            "selected": selected,
            "override": override,
            "has_override": bool(override),
        })
    return {"global": global_values, "courses": courses}


def save(ctx, value, course_id=None):
    if course_id is None:
        current = _global(ctx.settings)
        clean = _validate_value(value, current)
        changes = {f"organization.{key}": clean[key] for key in ("layout", "fallback", "week_detection", "week_naming",
                                                                 "folder_style", "file_style") if key in value}
        if changes:
            config.update(ctx.settings, changes)
        if "categories" in value or "rules" in value:
            config.save_organization(ctx.settings, clean["categories"], clean["rules"])
        return clean
    course = ctx.courses.get(int(course_id))
    if course is None:
        raise ValueError("unknown course")
    current = _global(ctx.settings)
    previous = ctx.course_organization.get(int(course_id)) or {}
    inherited = {**current, **previous}
    inherited["categories"] = {**current["categories"], **previous.get("categories", {})}
    override = {**previous}
    remove = {key for key, setting in value.items() if setting is None}
    supplied = {key: setting for key, setting in value.items() if setting is not None}
    clean = _validate_value(supplied, inherited)
    for key in remove:
        if key not in {"layout", "categories", "rules", "fallback", "week_detection", "week_naming", "folder_style", "file_style"}:
            raise ValueError(f"Unknown organization setting: {key}")
        override.pop(key, None)
    for key in supplied:
        override[key] = clean[key]
    with ctx.conn:
        if override:
            ctx.course_organization.set(int(course_id), override, ctx.ts())
        else:
            ctx.course_organization.delete(int(course_id))
    return override


def reset(ctx, course_id):
    course_id = int(course_id)
    if ctx.courses.get(course_id) is None:
        raise ValueError("unknown course")
    with ctx.conn:
        ctx.course_organization.delete(course_id)


def _course_settings(ctx, course):
    global_values = _global(ctx.settings)
    override = ctx.course_organization.get(course["id"]) or {}
    value = {**global_values, **override}
    value["categories"] = {**global_values["categories"], **override.get("categories", {})}
    value["rules"] = [*override.get("rules", []), *global_values["rules"]]
    folder = ctx.root / course["folder_rel"]
    sections = [row["name"] for row in ctx.structure.sections(course["id"])]
    children = list(folder.iterdir()) if folder.is_dir() else []
    suggestion = rules.infer_layout(sections, children)
    return value, suggestion


def _activity_type(ctx, cmid):
    activity = ctx.structure.activity(cmid) if cmid else None
    return activity["modname"] if activity else ""


def _folder_for(ctx, course, record, value, layout):
    activity_type = _activity_type(ctx, record.cmid)
    section_name = getattr(record, "section_name", "") or getattr(record, "sec_name", "")
    activity_name = getattr(record, "activity_name", "") or getattr(record, "moodle_name", "")
    category, confidence = rules.classify_category(
        value["categories"], section_name, activity_type, activity_name, record.filename, value["rules"])
    match = rules.matching_rule(value["rules"], section_name, activity_type, record.filename)
    selected_layout = match.get("layout", layout) if match else layout
    if selected_layout in ("auto", "existing"):
        selected_layout = layout
    if selected_layout == rules.CATEGORY:
        category = match.get("category") if match and match.get("category") else classify(
            value["categories"], record.filename, activity_name, section_name)
        folder = rules.destination(course["folder_rel"], rules.CATEGORY, category, None, record.section_no,
                                   section_name, activity_type, value["fallback"], value["week_naming"], value["folder_style"])
        return _existing(ctx.root, course["folder_rel"], folder), category, "matched", rules.CATEGORY
    week = rules.week_number(record.section_no, section_name, record.filename, activity_name,
                             value["week_detection"])
    if selected_layout == "week_only":
        confidence = "uncertain" if week is None else "matched"
    elif selected_layout == "week_category" and week is None:
        confidence = "uncertain"
    elif selected_layout == "flat":
        confidence = "matched"
    elif selected_layout == "moodle" and (section_name or record.section_no):
        confidence = "matched"
    folder = _existing(ctx.root, course["folder_rel"], rules.destination(
        course["folder_rel"], selected_layout, category, week, record.section_no, section_name, activity_type,
        value["fallback"], value["week_naming"], value["folder_style"]))
    week_parent = None
    if week and selected_layout in ("week_only", "week_category"):
        week_parent = ctx.root / course["folder_rel"]
    elif week and selected_layout == "category_week":
        week_parent = ctx.root / folder.rsplit("/", 1)[0]
    if week_parent:
        existing = week_dirs(week_parent).get(week)
        if existing:
            parts = folder.split("/")
            for i, part in enumerate(parts):
                if re.fullmatch(r"Week[\s_-]*0*\d+", part, re.I) and int(re.search(r"\d+", part).group()) == week:
                    parts[i] = existing.name
                    folder = "/".join(parts)
                    break
    return folder, category or value["fallback"], confidence, selected_layout


def _existing(root, course_rel, folder):
    if folder == course_rel:
        return folder
    cur, out = root / course_rel, [course_rel]
    for part in folder[len(course_rel):].strip("/").split("/"):
        names = sorted(d.name for d in cur.iterdir() if d.is_dir() and not d.name.startswith(".")) if cur.is_dir() else []
        if part not in names:
            key = name_key(part)
            part = next((name for name in names if name_key(name) == key), part)
        cur = cur / part
        out.append(part)
    return "/".join(out)


def _resolved_layout(ctx, course, value):
    if value["layout"] not in ("auto", "existing"):
        return value["layout"]
    folder = ctx.root / course["folder_rel"]
    children = list(folder.iterdir()) if folder.is_dir() else []
    return rules.existing_layout(children) or (rules.CATEGORY if value["layout"] == "auto" else "flat")


CATEGORY = rules.CATEGORY


def allocation(ctx, course, items):
    value, _ = _course_settings(ctx, course)
    layout = _resolved_layout(ctx, course, value)
    return {item.key: _folder_for(ctx, course, item, value, layout) for item in items}




def _skip_dir(ctx, name):
    hidden = set(ctx.settings.tree_hide or ()) | {ctx.settings.notes.get("output_dir") or "Notes"}
    return name.startswith((".", "_")) or name in hidden


def _folder_renames(ctx, course, style, naming=None):
    if style == "keep" and not naming:
        return []
    base = ctx.root / course["folder_rel"]
    found = []
    for top, dirs, _ in os.walk(base):
        dirs[:] = sorted(d for d in dirs if not _skip_dir(ctx, d) and not os.path.islink(os.path.join(top, d)))
        for name in dirs:
            found.append(Path(top, name))
    rows, claimed = [], {}
    for path in sorted(found, key=lambda p: (-len(p.parts), str(p))):
        week = WEEK_DIR.match(path.name) if naming else None
        new = format_name(rules.week_label(int(week.group(1)), naming) if week else path.name, style)
        if new == path.name:
            continue
        rel = path.relative_to(ctx.root).as_posix()
        parent = rel.rsplit("/", 1)[0]
        row = {"from": rel, "to": f"{parent}/{new}", "name": path.name, "dir": True, "collision": False}
        sibling = path.parent / new
        if sibling.exists() and not os.path.samefile(sibling, path):
            row["collision"], row["collision_reason"] = True, "A folder with the new name already exists."
        claimed.setdefault(f"{parent}/{new}".casefold(), []).append(row)
        rows.append(row)
    for group in claimed.values():
        if len(group) > 1:
            for row in group:
                row["collision"], row["collision_reason"] = True, "Two folders would get the same name."
    return rows


def _remapper(renames):
    names = {row["from"]: row["to"].rsplit("/", 1)[-1] for row in renames if not row["collision"]}

    def remap(rel):
        out, orig = [], []
        for part in rel.split("/"):
            orig.append(part)
            out.append(names.get("/".join(orig), part))
        return "/".join(out)
    return remap, {v: k for k, v in ((row["from"], remap(row["from"])) for row in renames if not row["collision"])}


def _unmap(rel, reverse):
    for new, old in sorted(reverse.items(), key=lambda item: -len(item[0])):
        if rel == new or rel.startswith(new + "/"):
            return old + rel[len(new):]
    return rel


def _course(ctx, course_id):
    course = ctx.courses.get(int(course_id))
    if course is None or not course["tracked"] or not course["folder_rel"]:
        raise ValueError("course is not followed")
    return course


def preview(ctx, course_id):
    course = _course(ctx, course_id)
    value, _ = _course_settings(ctx, course)
    layout = _resolved_layout(ctx, course, value)
    explicit = ctx.destinations.all()
    folders = _folder_renames(ctx, course, value["folder_style"], None if value["layout"] == "existing" else value["week_naming"])
    remap, reverse = _remapper(folders)
    proposed, occupied = [], {}
    records = [rec for rec in ctx.files.by_course(course["id"]) if rec.status == "downloaded" and not rec.adopted]
    for rec in records:
        source = remap(rec.rel_path)
        current = source.rsplit("/", 1)[0]
        confidence, selected_layout = "matched", layout
        if rec.key in explicit or value["layout"] == "existing" and layout == "flat":
            folder = current
        else:
            folder, _, confidence, selected_layout = _folder_for(ctx, course, rec, value, layout)
            folder = remap(folder)
            if selected_layout == rules.CATEGORY and source.startswith(folder + "/"):
                folder = current
        new_rel = f"{folder}/{format_name(source.rsplit('/', 1)[-1], value['file_style'], is_file=True)}"
        if new_rel == source:
            continue
        row = {"key": rec.key, "name": rec.filename, "from": source, "now": rec.rel_path, "to": new_rel,
               "ambiguous": confidence == "uncertain", "layout": selected_layout, "checked": True, "collision": False}
        target, origin = ctx.root / _unmap(new_rel, reverse), ctx.root / rec.rel_path
        if (target.exists() or target.is_symlink()) and not (target.exists() and os.path.samefile(target, origin)):
            row["collision"], row["collision_reason"] = True, "A file or folder already exists at the destination."
        occupied.setdefault(new_rel.casefold(), []).append(row)
        proposed.append(row)
    for group in occupied.values():
        if len(group) > 1:
            for row in group:
                row["collision"], row["collision_reason"] = True, "More than one file has this proposed destination."
    return {"course_id": course["id"], "course": course["fullname"], "layout": layout, "folders": folders, "moves": proposed,
            "conflicts": sum(row["collision"] for row in [*folders, *proposed])}


def preview_all(ctx):
    plans = [preview(ctx, course["id"]) for course in ctx.courses.tracked() if course["folder_rel"]]
    plans = [plan for plan in plans if plan["folders"] or plan["moves"]]
    return {"plans": plans, "files": sum(len(p["moves"]) for p in plans), "folders": sum(len(p["folders"]) for p in plans),
            "conflicts": sum(p["conflicts"] for p in plans)}


def apply(ctx, course_id, moves, layout_service, folders=None):
    course = _course(ctx, course_id)
    if not isinstance(moves, list):
        raise ValueError("moves must be a list")
    plan = preview(ctx, course["id"])
    wanted = sorted((row["from"], row["to"]) for row in plan["folders"] if not row["collision"])
    if folders is not None and sorted((str(r.get("from")), str(r.get("to"))) for r in folders) != wanted:
        raise ValueError("the folders changed since the preview; make a fresh preview")
    done = layout_service.rename_dirs([{"from": a, "to": b} for a, b in wanted]) if wanted else {"moved": [], "created": []}
    try:
        files = _apply_files(ctx, course, moves, layout_service)
    except (ValueError, OSError) as error:
        layout_service.undo(done["moved"], done["created"])
        raise ValueError(str(error)) from error
    return {"moved": [*done["moved"], *files["moved"]], "skipped": [], "created": sorted({*done["created"], *files["created"]})}


def apply_all(ctx, plans, layout_service):
    if not isinstance(plans, list):
        raise ValueError("plans must be a list")
    moved, created = [], []
    try:
        for plan in plans:
            result = apply(ctx, plan.get("course_id"), plan.get("moves") or [], layout_service, plan.get("folders") or [])
            moved += result["moved"]
            created += result["created"]
    except (ValueError, OSError) as error:
        layout_service.undo(moved, created)
        raise ValueError(f"nothing was changed: {error}") from error
    return {"moved": moved, "skipped": [], "created": sorted(set(created))}


def _apply_files(ctx, course, moves, layout_service):
    allowed_root = course["folder_rel"].rstrip("/") + "/"
    known = {rec.rel_path: rec for rec in ctx.files.by_course(course["id"])
             if rec.status == "downloaded" and not rec.adopted}
    clean = []
    seen_sources, seen_targets = set(), set()
    for move in moves:
        if not isinstance(move, dict) or not {"from", "to"}.issubset(move):
            raise ValueError("invalid organization move")
        if not move.get("checked", True):
            continue
        old, new = str(move.get("from", "")), str(move.get("to", ""))
        if not old.startswith(allowed_root) or not new.startswith(allowed_root):
            raise ValueError("organization moves must stay inside the course folder")
        if old not in known:
            raise ValueError("a proposed file changed; make a fresh preview")
        if old in seen_sources or new.casefold() in seen_targets:
            raise ValueError("two organization moves use the same source or destination")
        seen_sources.add(old)
        seen_targets.add(new.casefold())
        source = ctx.root / old
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"source file is no longer available: {old}")
        target = ctx.root / new
        if (target.exists() or target.is_symlink()) and not os.path.samefile(target, source):
            raise ValueError(f"destination already exists: {new}")
        clean.append({"from": old, "to": new})
    return layout_service.move_plan(clean, explicit=False)
