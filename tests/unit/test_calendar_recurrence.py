from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from moodle_app import config, db
from moodle_app.services import calendar, ics
from moodle_app.services.context import Ctx


@pytest.fixture
def ctx(tmp_path):
    home, root = tmp_path / "home", tmp_path / "study"
    home.mkdir()
    root.mkdir()
    settings = config.Settings(home=home, dest_root=root, timezone="UTC")
    conn = db.connect(home / "app.db")
    db.migrate(conn)
    value = Ctx(settings, conn)
    yield value
    conn.close()


def epoch(local, zone):
    return int(datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(zone)).timestamp())


def test_weekly_recurrence_preserves_wall_time_through_dst(ctx):
    zone = "America/New_York"
    calendar.add_event(ctx, "Seminar", epoch("2024-03-03T09:00:00", zone), epoch("2024-03-03T10:00:00", zone),
                       timezone=zone, recurrence={"freq": "weekly", "until": "2024-03-24"})
    items = calendar.build(ctx, epoch("2024-03-01T00:00:00", zone), epoch("2024-04-01T00:00:00", zone))["items"]
    starts = [datetime.fromtimestamp(item["start"], ZoneInfo(zone)) for item in items]
    assert [start.strftime("%Y-%m-%d %H:%M %z") for start in starts] == [
        "2024-03-03 09:00 -0500", "2024-03-10 09:00 -0400",
        "2024-03-17 09:00 -0400", "2024-03-24 09:00 -0400"]


def test_occurrence_edit_and_delete_do_not_change_the_series(ctx):
    zone = "Europe/London"
    event_id = calendar.add_event(ctx, "Study group", epoch("2024-01-01T18:00:00", zone),
                                  epoch("2024-01-01T19:00:00", zone), timezone=zone,
                                  recurrence={"freq": "weekly", "until": "2024-01-29"})
    initial = calendar.build(ctx, epoch("2024-01-01T00:00:00", zone), epoch("2024-02-01T00:00:00", zone))["items"]
    target = initial[1]
    calendar.update_event(ctx, event_id, "occurrence", target["occurrence_key"],
                          title="Rescheduled", start=target["start"] + 3600, end=target["end"] + 3600)
    calendar.delete_event(ctx, event_id, "occurrence", initial[2]["occurrence_key"])
    updated = calendar.build(ctx, epoch("2024-01-01T00:00:00", zone), epoch("2024-02-01T00:00:00", zone))["items"]
    assert len(updated) == 4
    assert updated[1]["title"] == "Rescheduled" and updated[1]["start"] == target["start"] + 3600
    assert [item["occurrence_key"] for item in updated] == [
        initial[0]["occurrence_key"], initial[1]["occurrence_key"], initial[3]["occurrence_key"],
        initial[4]["occurrence_key"]]
    feed = ics.build_ics([], events=ctx.events.all_for_ics())
    assert "RECURRENCE-ID;TZID=Europe/London:20240108T180000" in feed
    assert "DTSTART;TZID=Europe/London:20240108T190000" in feed
    assert "EXDATE;TZID=Europe/London:20240115T180000" in feed
    calendar.delete_event(ctx, event_id)
    assert calendar.build(ctx, epoch("2024-01-01T00:00:00", zone), epoch("2024-02-01T00:00:00", zone))["items"] == []


def test_recurrence_requires_known_timezone_and_bounded_end_date(ctx):
    start = epoch("2024-01-01T09:00:00", "UTC")
    with pytest.raises(ValueError, match="time zone"):
        calendar.add_event(ctx, "Invalid", start, timezone="Mars/Olympus")
    with pytest.raises(ValueError, match="512 occurrences"):
        calendar.add_event(ctx, "Too many", start, timezone="UTC",
                           recurrence={"freq": "daily", "until": "2026-01-01"})
    with pytest.raises(ValueError, match="cannot be before"):
        calendar.add_event(ctx, "Backwards", start, timezone="UTC",
                           recurrence={"freq": "weekly", "until": "2023-12-31"})
