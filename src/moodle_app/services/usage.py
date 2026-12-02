
from __future__ import annotations

import json
import time

from ..llm.providers import limits_line

KEY = "llm_limits"
STALE = 15 * 60


def load_limits(ctx):

    return ctx.settings_repo.get(KEY)


def save_limits(ctx, limits):

    if limits:
        with ctx.conn:
            ctx.settings_repo.set(KEY, limits)


def stale(limits, now=None):

    return not limits or (now or time.time()) - limits.get("seen", 0) > STALE


def app_tokens(ctx, since):

    tot = 0
    for r in ctx.conn.execute("SELECT summary FROM runs WHERE kind='notes' AND started>=? AND summary IS NOT NULL", (since,)):
        try:
            d = json.loads(r["summary"])
            tot += int(d.get("in", 0)) + int(d.get("out", 0))
        except (ValueError, TypeError):
            pass
    return tot


def _window(limits, name, now):
    w = ((limits or {}).get("windows") or {}).get(name)
    if not w:
        return None
    gone = bool(w.get("resets")) and w["resets"] <= now
    return {"util": 0.0 if gone else float(w.get("util", 0)), "resets": None if gone else (w.get("resets") or None)}


def summary(ctx, now=None):

    now = now or ctx.clock()
    limits = load_limits(ctx)
    return {"five_hour": _window(limits, "five_hour", now), "seven_day": _window(limits, "seven_day", now),
            "overage": (limits or {}).get("overage"), "seen": (limits or {}).get("seen"),
            "app_tokens_7d": app_tokens(ctx, now - 7 * 86400)}


def cli_line(ctx, now=None):

    now = now or ctx.clock()
    return f"{limits_line(load_limits(ctx), now)}  This app sent {app_tokens(ctx, now - 7 * 86400):,} tokens in the last 7 days."
