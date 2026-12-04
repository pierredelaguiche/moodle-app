from __future__ import annotations

import time
from pathlib import Path

from ..db import repos
from ..notes import extract, pages


class Cancelled(BaseException):
    pass


class Ctx:


    def __init__(self, settings, conn, moodle=None, log=print, clock=time.time):
        self.settings, self.conn, self.moodle, self.log, self.clock = settings, conn, moodle, log, clock
        self.run_id = None
        self.check = lambda: None
        self.progress = lambda done, total: None
        self.detail = lambda text: None
        self.item = lambda key, state, label=None: None
        self.bind = lambda fn: fn
        extract.configure_cache(settings.home / "cache" / "text")
        pages.configure_cache(settings.home / "cache" / "pages")
        self.urls = {}
        self.pending = {}
        self.site_url = settings.site_url
        self.settings_repo = repos.Settings(conn)
        self.courses = repos.Courses(conn)
        self.structure = repos.Structure(conn)
        self.files = repos.Files(conn)
        self.deadlines = repos.Deadlines(conn)
        self.announcements = repos.Announcements(conn)
        self.history = repos.History(conn)
        self.notes_manifest = repos.NotesManifest(conn)
        self.reviewed = repos.Reviewed(conn)
        self.todos = repos.Todos(conn)
        self.events = repos.Events(conn)
        self.targets = repos.Targets(conn)
        self.course_organization = repos.CourseOrganization(conn)
        self.destinations = repos.Destinations(conn)

    @property
    def root(self) -> Path:
        return self.settings.require_root()

    def ts(self) -> int:
        return int(self.clock())

    def change(self, kind, course_id=None, ref="", detail=None):
        self.history.add(self.run_id, self.ts(), kind, course_id, ref, detail)
