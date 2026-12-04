from __future__ import annotations

import re
import json
import hashlib
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from . import calendar

MAX_BYTES = 1_000_000
MAX_EVENTS = 500
_BYDAY = {"MO", "TU", "WE", "TH", "FR", "SA", "SU"}


def _unescape(value):
    return re.sub(r"\\([\\,;nN])", lambda match: "\n" if match.group(1).lower() == "n" else match.group(1), value)


def _properties(text):
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    events, current = [], None
    for line in unfolded.splitlines():
        if line == "BEGIN:VEVENT":
            if current is not None:
                raise ValueError("nested VEVENT blocks are invalid")
            current = {}
        elif line == "END:VEVENT":
            if current is None:
                raise ValueError("VEVENT end without a start")
            events.append(current)
            current = None
        elif current is not None and ":" in line:
            header, value = line.split(":", 1)
            bits = header.split(";")
            name = bits[0].upper()
            params = {}
            for bit in bits[1:]:
                if "=" in bit:
                    key, val = bit.split("=", 1)
                    params[key.upper()] = val.strip('"')
            current.setdefault(name, []).append((params, value))
    if current is not None:
        raise ValueError("VEVENT is missing END:VEVENT")
    if not events:
        raise ValueError("no events found in this iCalendar file")
    if len(events) > MAX_EVENTS:
        raise ValueError(f"iCalendar file is limited to {MAX_EVENTS} events")
    return events


def _prop(event, name, required=False):
    values = event.get(name, [])
    if len(values) > 1:
        raise ValueError(f"multiple {name} values are not supported")
    if not values:
        if required:
            raise ValueError(f"event is missing {name}")
        return {}, None
    return values[0]


def _parse_datetime(value, params, fallback_zone):
    is_date = params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", value) is not None
    zone_name = "UTC" if value.endswith("Z") else params.get("TZID") or fallback_zone
    try:
        zone = ZoneInfo(zone_name)
        if is_date:
            local = datetime.combine(datetime.strptime(value, "%Y%m%d").date(), time.min, zone)
        elif value.endswith("Z"):
            local = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        else:
            fmt = "%Y%m%dT%H%M%S" if len(value) == 15 else "%Y%m%dT%H%M"
            local = datetime.strptime(value, fmt).replace(tzinfo=zone)
    except (ValueError, KeyError) as error:
        raise ValueError(f"invalid iCalendar date/time: {value}") from error
    return int(local.timestamp()), zone_name, is_date


def _recurrence(value, start, zone_name):
    if not value:
        return None
    parts = {}
    for item in value.split(";"):
        if "=" not in item:
            raise ValueError("invalid RRULE")
        key, val = item.split("=", 1)
        key = key.upper()
        if key in parts:
            raise ValueError(f"duplicate RRULE field: {key}")
        parts[key] = val.upper()
    unsupported = set(parts) - {"FREQ", "UNTIL", "COUNT", "INTERVAL", "BYDAY", "WKST"}
    if unsupported:
        raise ValueError("unsupported RRULE fields: " + ", ".join(sorted(unsupported)))
    if parts.get("WKST", "MO") != "MO":
        raise ValueError("only Monday-based weekly recurrence is supported")
    freq = parts.get("FREQ", "").lower()
    if freq not in ("daily", "weekly"):
        raise ValueError("only DAILY and WEEKLY RRULEs are supported")
    out = {"freq": freq}
    if "COUNT" in parts:
        out["count"] = int(parts["COUNT"])
    if "INTERVAL" in parts:
        out["interval"] = int(parts["INTERVAL"])
    if "BYDAY" in parts:
        days = parts["BYDAY"].split(",")
        if any(day not in _BYDAY for day in days):
            raise ValueError("ordinal or invalid BYDAY values are not supported")
        out["byday"] = days
    if "UNTIL" in parts:
        until, _, _ = _parse_datetime(parts["UNTIL"], {}, zone_name)
        out["until"] = datetime.fromtimestamp(until, ZoneInfo(zone_name)).date().isoformat()
    normalized = calendar._normalize_recurrence(out, start, zone_name)
    return normalized


def parse(text, default_timezone="UTC"):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("choose a non-empty .ics file")
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"iCalendar files are limited to {MAX_BYTES // 1000} KB")
    events, seen = [], set()
    for event in _properties(text):
        _, uid = _prop(event, "UID", required=True)
        uid = _unescape(uid).strip()
        _, title = _prop(event, "SUMMARY", required=True)
        title = _unescape(title).strip()
        if not uid or not title:
            raise ValueError("each event needs a UID and a title")
        if uid in seen:
            raise ValueError(f"duplicate event UID in file: {uid}")
        seen.add(uid)
        start_params, start_value = _prop(event, "DTSTART", required=True)
        start, zone_name, all_day = _parse_datetime(start_value, start_params, default_timezone)
        end_params, end_value = _prop(event, "DTEND")
        if end_value:
            end, end_zone, end_all_day = _parse_datetime(end_value, end_params, zone_name)
            if end_zone != zone_name or end_all_day != all_day:
                raise ValueError(f"event '{title}' has an incompatible end time")
            if all_day:
                end -= 86400
        else:
            end = start if all_day else start + 3600
        if end < start:
            raise ValueError(f"event '{title}' ends before it starts")
        _, description = _prop(event, "DESCRIPTION")
        _, location = _prop(event, "LOCATION")
        note = _unescape(description or "")
        if location:
            note = (note + ("\n\n" if note else "") + "Location: " + _unescape(location)).strip()
        _, rule = _prop(event, "RRULE")
        recurrence = _recurrence(rule, start, zone_name) if rule else None
        exdates = []
        for params, value in event.get("EXDATE", []):
            for date_value in value.split(","):
                exdate, exzone, exall = _parse_datetime(date_value, params, zone_name)
                if exzone != zone_name or exall != all_day:
                    raise ValueError(f"event '{title}' has an incompatible EXDATE")
                exdates.append(exdate)
        if exdates and not recurrence:
            raise ValueError(f"event '{title}' uses EXDATE without a recurrence")
        if event.get("RDATE"):
            raise ValueError(f"event '{title}' uses unsupported RDATE values")
        item = {"uid": uid, "title": title[:200], "start": start, "end": end, "all_day": all_day,
                "timezone": zone_name, "recurrence": recurrence, "note": note[:1000], "exdates": exdates}
        item["source_hash"] = hashlib.sha256(json.dumps(item, sort_keys=True).encode("utf-8")).hexdigest()
        events.append(item)
    return events


def _same(existing, item):
    return bool(existing["source_hash"]) and existing["source_hash"] == item["source_hash"]


def preview(ctx, text):
    events = parse(text, ctx.settings.timezone)
    rows = []
    for item in events:
        existing = ctx.events.by_source_uid(item["uid"])
        action = "new" if existing is None else "unchanged" if _same(existing, item) else "update"
        rows.append({**item, "action": action})
    return {"events": rows, "new": sum(row["action"] == "new" for row in rows),
            "update": sum(row["action"] == "update" for row in rows),
            "unchanged": sum(row["action"] == "unchanged" for row in rows)}


def apply(ctx, text, selected):
    events = parse(text, ctx.settings.timezone)
    selected = set(selected or ())
    available = {item["uid"] for item in events}
    if not selected or not selected <= available:
        raise ValueError("select at least one event from the current preview")
    result = {"created": 0, "updated": 0, "unchanged": 0}
    prepared = {}
    for item in events:
        if item["uid"] in selected:
            prepared[item["uid"]] = calendar._clean(item["title"], item["start"], item["end"], item["all_day"], None,
                                                     item["note"], item["timezone"], item["recurrence"])
    with ctx.conn:
        for item in events:
            if item["uid"] not in selected:
                continue
            existing = ctx.events.by_source_uid(item["uid"])
            if existing is not None and _same(existing, item):
                result["unchanged"] += 1
                continue
            title, start, end, all_day, course_id, note, zone_name, recurrence = prepared[item["uid"]]
            if existing is None:
                event_id = ctx.events.add(title, start, end, all_day, course_id, note, ctx.ts(), zone_name,
                                          json.dumps(recurrence) if recurrence else "", item["uid"], item["source_hash"])
                result["created"] += 1
            else:
                event_id = existing["id"]
                ctx.events.update(event_id, title=title, start_ts=start, end_ts=end, all_day=all_day,
                                  course_id=course_id, note=note, timezone=zone_name,
                                  recurrence=json.dumps(recurrence) if recurrence else "", source_hash=item["source_hash"])
                ctx.events.clear_overrides(event_id)
                result["updated"] += 1
            event = ctx.events.get(event_id)
            if item["exdates"] and event["recurrence"]:
                recurrence = json.loads(event["recurrence"])
                keys = {key: start for key, start, _ in calendar._expand(event, recurrence)}
                for exdate in item["exdates"]:
                    key = next((key for key, start in keys.items() if start == exdate), None)
                    if key is not None:
                        start = keys[key]
                        fields = {"title": event["title"], "start_ts": start,
                                  "end_ts": start + (event["end_ts"] - event["start_ts"]) if event["end_ts"] else None,
                                  "all_day": event["all_day"], "course_id": event["course_id"], "note": event["note"]}
                        ctx.events.set_override(event_id, key, fields, cancelled=True)
    return result
