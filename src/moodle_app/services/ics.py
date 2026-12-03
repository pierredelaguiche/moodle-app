
from __future__ import annotations

import json
import time
from datetime import date, datetime, time as daytime, timedelta
from zoneinfo import ZoneInfo

CRLF = "\r\n"
DEFAULT_ALARMS = ("-P1D", "-PT1H")
EVENT_MINUTES = 30


def _esc(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\r", "\n")
            .replace("\n", "\\n"))


def _fold(line):

    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > (75 if not out else 74):
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return (CRLF + " ").join(out)


def _utc(ts):
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(ts))


def _event_datetime(ts, all_day, timezone):
    local = datetime.fromtimestamp(ts, ZoneInfo(timezone))
    return local.strftime("%Y%m%d" if all_day else "%Y%m%dT%H%M%S")


def _event_end(ts, all_day, timezone):
    local = datetime.fromtimestamp(ts, ZoneInfo(timezone))
    if all_day:
        return (local.date() + timedelta(days=1)).strftime("%Y%m%d")
    return local.strftime("%Y%m%dT%H%M%S")


def _rrule(recurrence, timezone, all_day):
    values = [f"FREQ={recurrence['freq'].upper()}"]
    if recurrence.get("interval", 1) != 1:
        values.append(f"INTERVAL={recurrence['interval']}")
    if recurrence.get("count") is not None:
        values.append(f"COUNT={recurrence['count']}")
    if recurrence.get("byday"):
        values.append("BYDAY=" + ",".join(recurrence["byday"]))
    if recurrence.get("until"):
        if all_day:
            values.append("UNTIL=" + date.fromisoformat(recurrence["until"]).strftime("%Y%m%d"))
        else:
            until = datetime.combine(date.fromisoformat(recurrence["until"]), daytime.max, ZoneInfo(timezone))
            values.append("UNTIL=" + _utc(int(until.timestamp())))
    return "RRULE:" + ";".join(values)


def _append_event(lines, uid, created, title, note, start, end, all_day, timezone, recurrence=None, recurrence_id=None):
    lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_utc(created)}"]
    if all_day:
        lines += [f"DTSTART;VALUE=DATE:{_event_datetime(start, True, timezone)}",
                  f"DTEND;VALUE=DATE:{_event_end(end if end is not None else start, True, timezone)}"]
        if recurrence_id:
            lines.insert(-2, f"RECURRENCE-ID;VALUE=DATE:{recurrence_id[:10].replace('-', '')}")
    else:
        lines += [f"DTSTART;TZID={timezone}:{_event_datetime(start, False, timezone)}",
                  f"DTEND;TZID={timezone}:{_event_datetime(end if end is not None else start + 3600, False, timezone)}"]
        if recurrence_id:
            lines.insert(-2, f"RECURRENCE-ID;TZID={timezone}:{recurrence_id.replace('-', '').replace(':', '')}")
    lines += [f"SUMMARY:{_esc(title)}", f"DESCRIPTION:{_esc(note)}"]
    if recurrence:
        lines.append(_rrule(recurrence, timezone, all_day))
    lines.append("END:VEVENT")


def build_ics(rows, name="Moodle deadlines", alarms=DEFAULT_ALARMS, events=()):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//moodle-app//deadlines//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{_esc(name)}"]
    for r in rows:
        done = r["status"] in ("submitted", "graded") or r["done"]
        title = ("\u2713 " if done else "") + f"[{r['course_short']}] {r['title']}"
        desc = [r["course_name"]]
        if r["status"] == "submitted":
            desc.append("Submitted")
        if r["status"] == "graded":
            desc.append("Graded" + (f": {r['grade_text']}" if r["grade_text"] else ""))
        if r["status"] == "unavailable":
            desc.append("Not available to you on Moodle")
        if r["cutoff_ts"]:
            desc.append("Cut-off: " + time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(r["cutoff_ts"])))
        if r["note"]:
            desc.append(r["note"])
        if r["url"]:
            desc.append(r["url"])
        lines += ["BEGIN:VEVENT", f"UID:{r['id']}@moodle-app", f"DTSTAMP:{_utc(r['updated'])}", f"DTSTART:{_utc(r['due_ts'])}",
                  f"DTEND:{_utc(r['due_ts'] + EVENT_MINUTES * 60)}", f"SEQUENCE:{r['seq']}", f"SUMMARY:{_esc(title)}",
                  f"DESCRIPTION:{_esc(chr(10).join(desc))}", f"CATEGORIES:{_esc(r['course_short'])}",
                  f"STATUS:{'CANCELLED' if r['gone'] else 'CONFIRMED'}"]
        if r["url"]:
            lines.append(f"URL:{r['url']}")
        if not r["gone"] and not done and r["status"] != "unavailable":
            for a in alarms:
                lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(title)}", f"TRIGGER:{a}", "END:VALARM"]
        lines.append("END:VEVENT")
    for e in events:
        title = e["title"] + (f" [{e['course_short']}]" if e["course_short"] else "")
        timezone = e["timezone"] or "UTC"
        recurrence = json.loads(e["recurrence"]) if e["recurrence"] else None
        overrides = e.get("overrides", {}) if isinstance(e, dict) else {}
        _append_event(lines, f"event-{e['id']}@moodle-app", e["created"], title, e["note"], e["start_ts"],
                      e["end_ts"], bool(e["all_day"]), timezone, recurrence)
        if recurrence:
            for key, override in overrides.items():
                if override["cancelled"]:
                    value = key.replace("-", "").replace(":", "")
                    lines.append(f"EXDATE;VALUE=DATE:{value[:8]}" if e["all_day"] else f"EXDATE;TZID={timezone}:{value}")
                    continue
                _append_event(lines, f"event-{e['id']}@moodle-app", e["created"],
                              override["title"] + (f" [{e['course_short']}]" if e["course_short"] else ""),
                              override["note"], override["start_ts"], override["end_ts"], bool(override["all_day"]),
                              timezone, recurrence_id=key)
    lines.append("END:VCALENDAR")
    return CRLF.join(_fold(ln) for ln in lines) + CRLF
