import pytest

from moodle_app import config, db
from moodle_app.services import calendar, ics, ics_import
from moodle_app.services.context import Ctx


FEED = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:weekly-seminar@example.test
DTSTART;TZID=America/New_York:20240303T090000
DTEND;TZID=America/New_York:20240303T100000
RRULE:FREQ=WEEKLY;COUNT=4;BYDAY=SU
EXDATE;TZID=America/New_York:20240317T090000
SUMMARY:Seminar\\, advanced
DESCRIPTION:Bring\\nnotes
END:VEVENT
BEGIN:VEVENT
UID:reading-day@example.test
DTSTART;VALUE=DATE:20240601
DTEND;VALUE=DATE:20240602
SUMMARY:Reading day
END:VEVENT
END:VCALENDAR
"""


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


def test_ics_preview_import_deduplicates_and_updates_by_uid(ctx):
    preview = ics_import.preview(ctx, FEED)
    assert (preview["new"], preview["update"], preview["unchanged"]) == (2, 0, 0)
    result = ics_import.apply(ctx, FEED, [item["uid"] for item in preview["events"]])
    assert result == {"created": 2, "updated": 0, "unchanged": 0}

    recurring = next(item for item in preview["events"] if item["uid"].startswith("weekly"))
    visible = calendar.build(ctx, recurring["start"] - 1, recurring["start"] + 40 * 86400)["items"]
    assert len(visible) == 3
    assert all(item["title"] == "Seminar, advanced" for item in visible)
    assert visible[0]["note"] == "Bring\nnotes"
    assert 17 not in [int(item["occurrence_key"][8:10]) for item in visible]
    feed = ics.build_ics([], events=ctx.events.all_for_ics())
    assert "RRULE:FREQ=WEEKLY;COUNT=4;BYDAY=SU" in feed
    assert "EXDATE;TZID=America/New_York:20240317T090000" in feed

    assert ics_import.preview(ctx, FEED)["unchanged"] == 2
    event_id = ctx.events.by_source_uid("weekly-seminar@example.test")["id"]
    calendar.update_event(ctx, event_id, title="My local title")
    assert ics_import.apply(ctx, FEED, ["weekly-seminar@example.test", "reading-day@example.test"]) == {
        "created": 0, "updated": 0, "unchanged": 2}
    assert ctx.events.get(event_id)["title"] == "My local title"
    changed = FEED.replace(r"SUMMARY:Seminar\, advanced", r"SUMMARY:Seminar\, revised")
    update = ics_import.preview(ctx, changed)
    assert update["update"] == 1 and update["unchanged"] == 1
    result = ics_import.apply(ctx, changed, ["weekly-seminar@example.test"])
    assert result == {"created": 0, "updated": 1, "unchanged": 0}
    assert len(ctx.events.all()) == 2
    assert ctx.events.by_source_uid("weekly-seminar@example.test")["title"] == "Seminar, revised"


def test_ics_import_rejects_bad_or_unbounded_events(ctx):
    with pytest.raises(ValueError, match="missing UID"):
        ics_import.parse("BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20240101T090000Z\nSUMMARY:No UID\nEND:VEVENT\nEND:VCALENDAR")
    with pytest.raises(ValueError, match="only DAILY and WEEKLY"):
        ics_import.parse(FEED.replace("FREQ=WEEKLY;COUNT=4;BYDAY=SU", "FREQ=MONTHLY;COUNT=4"), "UTC")
    with pytest.raises(ValueError, match="limited to 1000 KB"):
        ics_import.parse("x" * (ics_import.MAX_BYTES + 1))
