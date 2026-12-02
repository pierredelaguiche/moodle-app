ALTER TABLE events ADD COLUMN timezone TEXT NOT NULL DEFAULT 'UTC';
ALTER TABLE events ADD COLUMN recurrence TEXT NOT NULL DEFAULT '';
ALTER TABLE events ADD COLUMN source_uid TEXT;
ALTER TABLE events ADD COLUMN source_hash TEXT NOT NULL DEFAULT '';
CREATE UNIQUE INDEX idx_events_source_uid ON events(source_uid) WHERE source_uid IS NOT NULL;

CREATE TABLE event_overrides (
  event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  occurrence_key TEXT NOT NULL,
  title TEXT NOT NULL,
  start_ts INTEGER NOT NULL,
  end_ts INTEGER,
  all_day INTEGER NOT NULL,
  course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
  note TEXT NOT NULL DEFAULT '',
  cancelled INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(event_id, occurrence_key)
);
