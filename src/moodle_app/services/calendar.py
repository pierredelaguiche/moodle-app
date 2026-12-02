
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import tracker

DAY = 86400


def build(ctx, start_ts, end_ts, include_hidden=False, now=None):
    now = now or ctx.ts()
    if end_ts <= start_ts or end_ts - start_ts > 400 * DAY:
        raise ValueError("bad date range")
    items = []
    for r in ctx.deadlines.between(start_ts, end_ts, include_hidden):
        done = bool(r["done"]) or r["status"] in ("submitted", "graded")
        items.append({"id": r["id"], "type": "deadline", "title": r["title"], "course": r["course_short"], "course_id": r["course_id"],
                      "start": r["due_ts"], "end": None, "all_day": False, "kind": r["kind"], "done": done, "hidden": bool(r["hidden"]),
                      "overdue": not done and r["due_ts"] < now, "url": r["url"], "status": r["status"], "note": r["note"]})
    for event in ctx.events.between(start_ts, end_ts):
        recurrence = json.loads(event["recurrence"]) if event["recurrence"] else None
        if not recurrence:
            items.append(_event_item(event, event["start_ts"], event["end_ts"], event["all_day"], None, None))
            continue
        overrides = ctx.events.overrides(event["id"])
        for occurrence_key, start, end in _expand(event, recurrence):
            override = overrides.get(occurrence_key)
            if override and override["cancelled"]:
                continue
            values = {
                "title": override["title"] if override else event["title"],
                "start_ts": override["start_ts"] if override else start,
                "end_ts": override["end_ts"] if override else (start + (event["end_ts"] - event["start_ts"]) if event["end_ts"] else None),
                "all_day": override["all_day"] if override else event["all_day"],
                "course_id": override["course_id"] if override else event["course_id"],
                "note": override["note"] if override else event["note"],
            }
            if values["start_ts"] < end_ts and (values["end_ts"] is None or values["end_ts"] >= start_ts):
                items.append(_event_item(event, values["start_ts"], values["end_ts"], values["all_day"],
                                         occurrence_key, recurrence, values))
    items.sort(key=lambda i: (i["start"], i["title"]))
    terms = [c["startdate"] for c in ctx.courses.tracked() if c["startdate"]]
    return {"from": start_ts, "to": end_ts, "now": now, "term_start": min(terms) if terms else None,
            "courses": [{"id": c["id"], "short": c["shortname"]} for c in ctx.courses.tracked()], "items": items}


def _event_item(event, start, end, all_day, occurrence_key, recurrence, values=None):
    values = values or event
    identity = f"e{event['id']}" + (f":{occurrence_key}" if occurrence_key else "")
    return {"id": identity, "type": "event", "event_id": event["id"], "title": values["title"],
            "course": event["course_short"] or "", "course_id": values["course_id"], "start": start, "end": end,
            "all_day": bool(all_day), "kind": "event", "done": False, "hidden": False, "overdue": False, "url": "",
            "status": "", "note": values["note"], "timezone": event["timezone"], "occurrence_key": occurrence_key,
            "recurrence": recurrence, "series": bool(recurrence), "master_start": event["start_ts"],
            "master_end": event["end_ts"]}


def _zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, TypeError, ValueError) as error:
        raise ValueError(f"unknown or unavailable time zone: {name}") from error


def _normalize_recurrence(recurrence, start_ts, timezone):
    if not recurrence:
        return None
    if not isinstance(recurrence, dict) or set(recurrence) - {"freq", "until", "count", "interval", "byday"}:
        raise ValueError("recurrence must be daily or weekly and be bounded by an end date or count")
    freq, until = recurrence.get("freq"), recurrence.get("until")
    if freq not in ("daily", "weekly") or (until is None and recurrence.get("count") is None):
        raise ValueError("recurrence must be daily or weekly and be bounded by an end date or count")
    try:
        last_day = date.fromisoformat(until) if until else None
        count = int(recurrence["count"]) if recurrence.get("count") is not None else None
        interval = int(recurrence.get("interval", 1))
    except (ValueError, TypeError) as error:
        raise ValueError("recurrence end date, count or interval is invalid") from error
    if count is not None and not 1 <= count <= 512:
        raise ValueError("recurrence count must be between 1 and 512")
    if interval < 1 or interval > 52:
        raise ValueError("recurrence interval must be between 1 and 52")
    day_codes = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
    byday = recurrence.get("byday")
    if byday is not None:
        if freq != "weekly" or not isinstance(byday, (list, tuple)) or not byday or any(day not in day_codes for day in byday):
            raise ValueError("BYDAY is only supported for weekly recurrence")
        byday = sorted(set(byday), key=day_codes.index)
    local_start = datetime.fromtimestamp(int(start_ts), _zone(timezone))
    if last_day is not None and last_day < local_start.date():
        raise ValueError("recurrence end date cannot be before its first occurrence")
    if last_day:
        interval_days = interval if freq == "daily" else 7 * interval
        occurrences = (last_day - local_start.date()).days // interval_days + 1
        if freq == "weekly":
            occurrences *= len(byday or [local_start.weekday()])
    else:
        occurrences = count
    if count is not None:
        occurrences = min(occurrences, count)
    if occurrences > 512:
        raise ValueError("recurrence is limited to 512 occurrences; choose an earlier end date")
    normalized = {"freq": freq}
    if last_day:
        normalized["until"] = last_day.isoformat()
    if count is not None:
        normalized["count"] = count
    if interval != 1:
        normalized["interval"] = interval
    if byday:
        normalized["byday"] = byday
    return normalized


def _expand(event, recurrence):
    zone = _zone(event["timezone"])
    first = datetime.fromtimestamp(event["start_ts"], zone)
    until = date.fromisoformat(recurrence["until"]) if recurrence.get("until") else None
    interval = int(recurrence.get("interval", 1))
    duration = event["end_ts"] - event["start_ts"] if event["end_ts"] else None
    count = recurrence.get("count")
    emitted = 0
    if recurrence["freq"] == "daily":
        limit = (until - first.date()).days // interval + 1 if until else count
        for index in range(min(limit, 512)):
            local = first + timedelta(days=index * interval)
            if count and emitted >= count:
                break
            emitted += 1
            start = int(local.timestamp())
            key = local.strftime("%Y-%m-%dT%H:%M:%S")
            yield key, start, start + duration if duration is not None else None
        return
    day_codes = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
    weekdays = [day_codes.index(day) for day in recurrence.get("byday", [day_codes[first.weekday()]])]
    first_monday = first.date() - timedelta(days=first.weekday())
    weeks = (until - first.date()).days // (7 * interval) + 2 if until else 512
    for week in range(min(weeks, 512)):
        monday = first_monday + timedelta(days=week * interval * 7)
        if until and monday > until:
            break
        for weekday in weekdays:
            local_date = monday + timedelta(days=weekday)
            local = datetime.combine(local_date, first.timetz().replace(tzinfo=None), zone)
            if local < first or (until and local.date() > until):
                continue
            if count and emitted >= count:
                return
            emitted += 1
            start = int(local.timestamp())
            key = local.strftime("%Y-%m-%dT%H:%M:%S")
            yield key, start, start + duration if duration is not None else None


def _clean(title, start, end, all_day, course_id, note, timezone, recurrence):
    title = (title or "").strip()
    if not title:
        raise ValueError("an event needs a title")
    start = int(start)
    end = int(end) if end not in (None, "") else None
    if end is not None and end < start:
        raise ValueError("the end is before the start")
    timezone = str(timezone or "UTC").strip()
    _zone(timezone)
    recurrence = _normalize_recurrence(recurrence, start, timezone)
    return (title[:200], start, end, 1 if all_day else 0,
            (int(course_id) if course_id not in (None, "") else None), (note or "")[:1000], timezone, recurrence)


def add_event(ctx, title, start, end=None, all_day=False, course_id=None, note="", timezone=None, recurrence=None,
              source_uid=None):
    t, s, e, a, c, n, z, r = _clean(title, start, end, all_day, course_id, note,
                                   timezone or ctx.settings.timezone, recurrence)
    if c is not None and not ctx.courses.get(c):
        raise ValueError("unknown course")
    with ctx.conn:
        return ctx.events.add(t, s, e, a, c, n, ctx.ts(), z, json.dumps(r) if r else "", source_uid)


def update_event(ctx, id_, scope="series", occurrence_key=None, **f):
    old = ctx.events.get(id_)
    if old is None:
        raise ValueError("unknown event")
    merged = {"title": old["title"], "start": old["start_ts"], "end": old["end_ts"], "all_day": old["all_day"],
              "course_id": old["course_id"], "note": old["note"], "timezone": old["timezone"],
              "recurrence": json.loads(old["recurrence"]) if old["recurrence"] else None, **f}
    t, s, e, a, c, n, z, r = _clean(
        merged["title"], merged["start"], merged["end"], merged["all_day"], merged["course_id"], merged["note"],
        merged["timezone"], merged["recurrence"] if scope == "series" else None)
    fields = {"title": t, "start_ts": s, "end_ts": e, "all_day": a, "course_id": c, "note": n}
    if c is not None and not ctx.courses.get(c):
        raise ValueError("unknown course")
    with ctx.conn:
        if scope == "occurrence":
            if not old["recurrence"] or not occurrence_key or occurrence_key not in {
                    key for key, _, _ in _expand(old, json.loads(old["recurrence"]))}:
                raise ValueError("unknown recurring occurrence")
            ctx.events.set_override(id_, occurrence_key, fields)
        elif scope == "series":
            ctx.events.update(id_, **fields, timezone=z, recurrence=json.dumps(r) if r else "")
            ctx.events.clear_overrides(id_)
        else:
            raise ValueError("scope must be occurrence or series")


def delete_event(ctx, id_, scope="series", occurrence_key=None):
    old = ctx.events.get(id_)
    if old is None:
        raise ValueError("unknown event")
    with ctx.conn:
        if scope == "occurrence":
            if not old["recurrence"] or not occurrence_key or occurrence_key not in {
                    key for key, _, _ in _expand(old, json.loads(old["recurrence"]))}:
                raise ValueError("unknown recurring occurrence")
            start = next(start for key, start, _ in _expand(old, json.loads(old["recurrence"])) if key == occurrence_key)
            fields = {"title": old["title"], "start_ts": start,
                      "end_ts": start + (old["end_ts"] - old["start_ts"]) if old["end_ts"] else None,
                      "all_day": old["all_day"], "course_id": old["course_id"], "note": old["note"]}
            ctx.events.set_override(id_, occurrence_key, fields, cancelled=True)
        elif scope == "series":
            ctx.events.delete(id_)
        else:
            raise ValueError("scope must be occurrence or series")
