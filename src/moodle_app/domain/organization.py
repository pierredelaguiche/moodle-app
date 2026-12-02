from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .classify import FALLBACK, classify
from .naming import format_name
from .util import safe_name
from .weeks import SECTION_WEEK, week_dirs, week_for

LAYOUTS = ("auto", "week_only", "week_category", "category_week", "moodle", "flat", "existing")
CATEGORY = "category"
WEEK_DIR = re.compile(r"^week[\s_-]*0*\d+$", re.I)
DEFAULT_FALLBACK = "Unsorted"


def existing_layout(children=()):
    root_week_dirs = [Path(p) for p in children if WEEK_DIR.fullmatch(Path(p).name) and Path(p).is_dir()]
    if root_week_dirs:
        if any(any(child.is_dir() for child in week.iterdir()) for week in root_week_dirs):
            return "week_category"
        return "week_only"
    return None


def infer_layout(section_names=(), children=(), classifications=()):
    children = [Path(p) for p in children]
    found = existing_layout(children)
    if found:
        return found
    if any(p.is_dir() and week_dirs(p) for p in children):
        return "category_week"
    named_weeks = {int(m.group(1)) for name in section_names if (m := SECTION_WEEK.search(name or ""))}
    if len(named_weeks) >= 2:
        return "week_category" if len({c for c in classifications if c}) > 1 else "week_only"
    if any((name or "").strip() for name in section_names):
        return "moodle"
    return "flat"


def matching_rule(rules, section_name, activity_type, filename):
    for rule in rules or ():
        section = str(rule.get("section", "")).strip().casefold()
        activity = str(rule.get("activity_type", "")).strip().casefold()
        pattern = str(rule.get("filename", "")).strip().casefold()
        if not (section or activity or pattern):
            continue
        if section and section not in (section_name or "").casefold():
            continue
        if activity and activity != (activity_type or "").casefold():
            continue
        if pattern and not fnmatch.fnmatchcase((filename or "").casefold(), pattern):
            continue
        return rule
    return None


def classify_category(categories, section_name, activity_type, activity_name, filename, rules=()):
    rule = matching_rule(rules, section_name, activity_type, filename)
    if rule and rule.get("category"):
        return str(rule["category"]), "rule"
    category = classify(categories, filename, activity_name, section_name, activity_type)
    if category != FALLBACK and category in categories:
        return category, "matched"
    return None, "uncertain"


def destination(course_rel, layout, category, week, section_no, section_name, activity_type,
                fallback=DEFAULT_FALLBACK, week_naming="Week NN", folder_style="keep"):
    course_rel = course_rel.rstrip("/")
    category = "" if category == "." else safe_name(category or fallback)
    week = int(week or 0)
    if layout == "week_only" and week:
        parts = [week_label(week, week_naming)]
    elif layout == "week_category" and week:
        parts = [week_label(week, week_naming), *([category] if category else [])]
    elif layout == "category_week":
        parts = ([category] if category else []) + ([week_label(week, week_naming)] if week else [])
    elif layout == "moodle":
        section = safe_name(section_name) if (section_name or "").strip() else (
            f"Section {int(section_no):02d}" if section_no else "General")
        kind = safe_name(_activity_label(activity_type)) if (activity_type or "").strip() else category
        parts = [section, *([kind] if kind else [])]
    elif layout == "flat":
        parts = []
    elif layout == CATEGORY:
        parts = [category] if category else []
    elif layout in ("existing", "week_only", "week_category"):
        parts = [fallback]
    else:
        raise ValueError(f"unknown course layout: {layout}")
    parts = [format_name(part, folder_style) for part in parts]
    return "/".join([course_rel, *parts]) if parts else course_rel


def week_number(section_no, section_name, filename, activity_name, detection="automatic"):
    if detection == "off":
        return None
    no = 0 if detection == "automatic" else section_no
    number = week_for(no, section_name or "", filename or "", activity_name or "", lead=True)[0]
    return number or None


def week_label(week, naming):
    if naming == "Week N":
        return f"Week {week}"
    if naming != "Week NN":
        raise ValueError(f"unknown week folder naming style: {naming}")
    return f"Week {week:02d}"


def _activity_label(activity_type):
    return {
        "assign": "Assignments",
        "book": "Books",
        "folder": "Folders",
        "forum": "Forums",
        "glossary": "Glossaries",
        "label": "Labels",
        "page": "Pages",
        "quiz": "Quizzes",
        "resource": "Resources",
        "url": "Links",
    }.get((activity_type or "").casefold(), activity_type)
