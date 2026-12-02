CREATE TABLE course_organization (
  course_id INTEGER PRIMARY KEY REFERENCES courses(id) ON DELETE CASCADE,
  value TEXT NOT NULL,
  updated INTEGER NOT NULL
);

CREATE TABLE file_destinations (
  key TEXT PRIMARY KEY REFERENCES files(key) ON DELETE CASCADE,
  folder_rel TEXT NOT NULL
);
