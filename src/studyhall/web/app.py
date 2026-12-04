
from __future__ import annotations

import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path

from ..domain import deadlines as deadline_rules
from ..domain import years
from ..domain.text import html_to_text
from ..config import mounts, to_host
from ..host import get_bridge
from ..services import addons as addons_service
from ..services import archives as archives_service
from ..services import calendar as calendar_service
from ..services import digest as digest_service
from ..services import ics as ics_service
from ..services import latex as latex_service
from ..services import organization as organization_service
from ..services import reorganize as reorganize_service
from ..services import sync as sync_service
from ..services import tracker as tracker_service
from ..services.editor import MAX_BYTES, RAW_TYPES, TEXT_SUFFIXES, Editor
from ..services.files import FileService
from ..services.layout import Layout
from ..services.setup import Setup
from ..services.tree import build_tree
from . import jobs
from .jobs import BACKGROUND, USER, Jobs



class _AddonIdle(Exception):
    pass

class App:
    def __init__(self, ctx, bridge=None):
        self.x = ctx
        self.bridge = bridge or get_bridge(ctx.settings.home)
        self.lock = threading.RLock()
        self.jobs = Jobs()
        self.scanned_at, self.scan_error = None, None
        self.signed_out = False
        self.token = secrets.token_urlsafe(24)
        self.files = FileService(ctx)
        self.layout = Layout(ctx)
        self._editor, self._editor_root = None, None
        ctx.log = self._log
        ctx.check, ctx.progress, ctx.detail = jobs.check, jobs.progress, jobs.detail
        ctx.item, ctx.bind = jobs.item, jobs.bound

    def _log(self, msg):
        print(msg)


    TITLES = {"refresh": "Checking Moodle", "download": "Downloading", "notes": "Writing notes", "audio": "Audio guide"}

    def start(self, name, fn, title=None, items=None, unit=""):

        background = name == "refresh"
        return self.jobs.submit(name, fn, title or self.TITLES.get(name, name), priority=BACKGROUND if background else USER, coalesce=background,
                                items=items, unit=unit)

    def _labels(self, keys, records=False):
        out = []
        for k in keys:
            p = self.x.pending.get(k)
            name = p.item.filename if p is not None else ""
            if not name and records:
                r = self.x.files.get(k)
                name = getattr(r, "filename", "") if r else ""
            out.append((k, name or k))
        return out

    @property
    def job(self):
        return self.jobs.latest()

    def stop(self, timeout=8.0):

        ok = self.jobs.shutdown(timeout)
        addons_service.get(self.x.settings).stop_voice()
        if getattr(self, "_chat", None) is not None:
            self._chat.stop_all()
        self.clean_previews()
        if ok:
            with self.lock:
                try:
                    self.x.conn.commit()
                except Exception:
                    pass
        return ok

    def _idle_during_network(self, m):

        orig = m.call

        def call(fn, **params):
            free = not self.x.conn.in_transaction
            if free:
                try:
                    self.lock.release()
                except RuntimeError:
                    free = False
            try:
                return orig(fn, **params)
            finally:
                if free:
                    self.lock.acquire()
        m.call = call
        return lambda: m.__dict__.pop("call", None)

    @property
    def addons(self):
        return addons_service.get(self.x.settings)

    def install_addon(self, which):
        fn = {"claude": self.addons.install_claude, "kokoro": self.addons.install_kokoro}.get(which)
        if fn is None:
            raise ValueError("unknown add-on: " + which)
        if self.jobs.busy("addon"):
            raise ValueError("an add-on is already being installed")
        return self.start("addon", lambda: fn(jobs.check, jobs.detail), "Installing " + {"claude": "Claude Code", "kokoro": "Kokoro voice"}[which])

    def extract_archive(self, rel):
        if not archives_service.is_archive(rel):
            raise ValueError("choose a .zip file")

        def run():
            with self.lock:
                r = archives_service.extract(self.x.root, rel)
            print(f"Extracted {r['files']} file{'s' if r['files'] != 1 else ''} to {r['dir']}")
            return r
        return self.start("extract", run, "Extracting " + Path(rel).name)

    def remove_addon(self, which):
        if which != "kokoro":
            raise ValueError("only the Kokoro add-on can be removed here")
        if self.jobs.busy("addon"):
            raise ValueError("wait for the add-on install to finish")
        self.addons.remove_kokoro()
        return self.addons.status()

    def voice_addon(self, on):
        if on:
            self.addons.start_voice()
        else:
            self.addons.stop_voice()
        return self.addons.status()

    @property
    def setup(self):
        if not hasattr(self, "_setup"):
            self._setup = Setup(self.x, self.lock)
        return self._setup

    def refresh(self, what=None):
        import time
        if self.x.moodle is None:
            self.scan_error = "Moodle is not set up yet. Open Help and follow the quick start."
            return
        with self.lock:
            m = self.x.moodle
            restore = self._idle_during_network(m) if m is not None else (lambda: None)
            try:
                sync_service.run_sync(self.x, what=what)
                self.scanned_at, self.scan_error, self.signed_out = time.time(), None, False
            except Exception as e:
                self.scan_error = str(e)
                self.signed_out = getattr(e, "code", "") in ("invalidtoken", "accessexception")
                print(f"! Moodle check failed: {e}")
            finally:
                restore()

    def download(self, keys):
        keys = list(keys)

        def work():
            with self.lock:
                chosen = [self.x.pending[k] for k in keys if k in self.x.pending]
            have = {e.item.key for e in chosen}
            for k in keys:
                if k not in have:
                    jobs.item(k, "skipped")
            if not chosen:
                print("Nothing to download.")
                return
            print(f"Downloading {len(chosen)} file(s)...")
            c = self.files.download(chosen, lock=self.lock)
            print(f"Done: {c['new']} new, {c['upd']} updated, {c['same']} identical to existing, {c['failed']} failed.")
            jobs.check()
            print("Checking the files on Moodle again...")
            self.refresh(what={"files"})
        keys = list(dict.fromkeys(keys))
        return self.start("download", work, f"Downloading {len(keys)} file{'s' if len(keys) != 1 else ''}", items=self._labels(keys), unit="download")

    def place(self, keys, dir_rel, download=True):

        keys = [k for k in keys if self.x.files.get(k)]
        dir_rel = self.layout._norm(dir_rel)
        for part in (dir_rel.split("/") if dir_rel else []):
            from ..services.layout import clean_name
            clean_name(part)
        if not keys:
            raise ValueError("no Moodle files to place")

        def work():
            here = set()
            with self.lock:
                need_check = False
                with self.x.conn:
                    for k in keys:
                        r = self.x.files.get(k)
                        if not r:
                            continue
                        if r.status == "downloaded" and r.rel_path and (self.x.root / r.rel_path).exists():
                            jobs.item(k, "same")
                            here.add(k)
                            continue
                        self.x.targets.set(k, dir_rel)
                        if r.status == "ignored":
                            self.files.unignore([k])
                            need_check = True
                        elif r.status == "downloaded":
                            self.files.redownload(k)
                            need_check = True
                        else:
                            self.layout.retarget([k], dir_rel)
            if not download:
                print(f"Saved the destination for {len(keys)} file(s).")
                return
            if need_check:
                print("Asking Moodle for those files...")
                self.refresh(what={"files"})
            with self.lock:
                chosen = [self.x.pending[k] for k in keys if k in self.x.pending and self.x.pending[k].kind == "NEW"]
            have = {e.item.key for e in chosen}
            for k in keys:
                if k not in have and k not in here:
                    jobs.item(k, "skipped")
            if not chosen:
                print("Nothing to download (Moodle did not list them, or they are already here).")
                return
            print(f"Downloading {len(chosen)} file(s) into {dir_rel or 'the study folder'}...")
            c = self.files.download(chosen, lock=self.lock)
            print(f"Done: {c['new']} new, {c['same']} identical to existing, {c['failed']} failed.")
        if not download:
            return self.start("download", work, "Saving the destination")
        return self.start("download", work, f"Downloading {len(keys)} file{'s' if len(keys) != 1 else ''}", items=self._labels(keys, records=True), unit="download")


    @property
    def ai(self):
        from ..services.ai import AI
        if getattr(self, "_ai", None) is None:
            self._ai = AI(self.x, self.lock)
        return self._ai


    @property
    def chat(self):
        from ..services.chat import Chat
        if getattr(self, "_chat", None) is None:
            self._chat = Chat(self.x, self.lock, ai=self.ai)
        return self._chat


    def safe_path(self, rel):
        root = self.x.root.resolve()
        p = (root / rel).resolve()
        if root not in p.parents and p != root:
            raise ValueError("path is outside the study folder")
        return p

    OPEN_OK = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".odt", ".odp", ".ods",
               ".txt", ".md", ".csv", ".rtf", ".pages", ".key", ".numbers", ".epub", ".mp3", ".mp4", ".mov", ".wav", ".m4a"}

    def open_external(self, rel):
        p = self.editor.resolve(rel)
        if p.suffix.lower() not in self.OPEN_OK:
            raise ValueError(f"{p.suffix or 'this type'} files are not opened from here")
        self.bridge.open(p)

    PREVIEW_MAX = 60_000_000

    @property
    def preview_dir(self):
        return self.x.settings.home / "tmp" / "preview"

    def preview(self, key):

        rec, url = self.x.files.get(key), self.x.urls.get(key)
        if not rec:
            raise ValueError("unknown file")
        suffix = Path(rec.filename).suffix.lower()
        if suffix not in RAW_TYPES and suffix not in TEXT_SUFFIXES:
            raise ValueError(f"{suffix or 'this type of'} files have no preview; download it to open it")
        if not url:
            raise ValueError("Moodle has not listed this file in this session yet. Use Check Moodle, then try again")
        if (rec.size or 0) > self.PREVIEW_MAX:
            raise ValueError("this file is too large to preview")
        d = self.preview_dir
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f"{secrets.token_hex(8)}{suffix}"
        try:
            self.x.moodle.download(url, tmp)
            data = tmp.read_bytes()
        finally:
            tmp.unlink(missing_ok=True)
        if suffix in TEXT_SUFFIXES:
            if len(data) > MAX_BYTES:
                raise ValueError("this text file is too large to preview")
            return data, "text/plain; charset=utf-8"
        return data, RAW_TYPES[suffix]

    def clean_previews(self):
        shutil.rmtree(self.preview_dir, ignore_errors=True)

    def delete(self, rel):
        p = self.safe_path(rel)
        if p.is_symlink() or not p.is_file():
            raise ValueError("only regular files can be deleted")
        return self.bridge.trash(p)

    def tree(self):
        with self.lock:
            return build_tree(self.x, self.scanned_at, self.scan_error)

    def deadlines(self):
        now = self.x.ts()
        with self.lock:
            rows = self.x.deadlines.upcoming(now - digest_service.OVERDUE_WINDOW, include_hidden=True)
        return {"now": now, "items": [{
            "id": r["id"], "course": r["course_short"], "title": r["title"], "due_ts": r["due_ts"], "kind": r["kind"],
            "status": r["status"], "grade": r["grade_text"], "url": r["url"], "done": bool(r["done"]), "hidden": bool(r["hidden"]),
            "overdue": deadline_rules.overdue(r, now), "cutoff_ts": r["cutoff_ts"], "gone": bool(r["gone"]),
            "note": r["note"]} for r in rows]}

    def set_deadline(self, id_, **flags):
        with self.lock, self.x.conn:
            if not self.x.deadlines.get(id_):
                raise ValueError("unknown deadline")
            clean = {k: int(v) if k != "note" else str(v)[:500] for k, v in flags.items()}
            note = {k: v for k, v in clean.items() if k == "note"}
            if note:
                self.x.deadlines.set_flag(id_, **note)
            shared = {k: v for k, v in clean.items() if k != "note"}
            if shared:
                for twin in self.x.deadlines.twins(id_):
                    self.x.deadlines.set_flag(twin, **shared)

    def announcements(self):
        with self.lock:
            rows = self.x.announcements.recent(60)
        return {"items": [{"id": r["id"], "course": r["course_short"], "subject": r["subject"], "author": r["author"],
                           "created": r["created"], "read": bool(r["read"]), "text": html_to_text(r["message"])[:4000]} for r in rows]}

    def history(self, limit=150):
        with self.lock:
            rows = self.x.history.recent_changes(limit)
            courses = {c["id"]: c["shortname"] for c in self.x.courses.all()}
        out = []
        for r in rows:
            try:
                detail = json.loads(r["detail"]) if r["detail"] else {}
            except ValueError:
                detail = {}
            out.append({"ts": r["ts"], "kind": r["kind"], "course": courses.get(r["course_id"], ""), "ref": r["ref"], "detail": detail})
        return {"items": out}

    @property
    def editor(self):
        root = self.x.root
        if self._editor is None or self._editor_root != root:
            self._editor, self._editor_root = Editor(root, self.x.settings.home), root
        return self._editor

    def badges(self):

        with self.lock:
            now = self.x.ts()
            c = self.x.conn
            pending = [r for r in self.x.files.all() if r.status == "pending" and archives_service.is_archive(r.filename or r.rel_path)]
            unpacked = archives_service.extracted_for(self.x, pending) if pending else {}
            return {"new_files": c.execute("SELECT COUNT(*) FROM files WHERE status='pending'").fetchone()[0] - len(unpacked),
                    "updates": c.execute("SELECT COUNT(*) FROM files WHERE status='downloaded' AND upd_modified IS NOT NULL").fetchone()[0],
                    "unread": c.execute("SELECT COUNT(*) FROM announcements a JOIN courses c ON c.id=a.course_id WHERE a.read=0").fetchone()[0],
                    "overdue": c.execute("SELECT COUNT(*) FROM deadlines WHERE " + deadline_rules.OVERDUE_SQL,
                                         (now, now - deadline_rules.OVERDUE_WINDOW)).fetchone()[0],
                    "due_soon": c.execute("SELECT COUNT(*) FROM deadlines WHERE gone=0 AND hidden=0 AND done=0 AND status='open' "
                                          "AND due_ts>=? AND due_ts<?", (now, now + 3 * 86400)).fetchone()[0],
                    "scanned_at": self.scanned_at, "scan_error": self.scan_error, "signed_out": self.signed_out, "now": now,
                    "running": self.jobs.busy(), "syncing": self.jobs.busy("refresh")}

    def digest(self):
        with self.lock:
            d = digest_service.build(self.x)
            d["text"] = digest_service.render_text(d)
            return d

    def tracker(self):
        with self.lock:
            return tracker_service.build(self.x)

    def calendar(self, start, end, include_hidden):
        with self.lock:
            return calendar_service.build(self.x, start, end, include_hidden)

    def compile_latex(self, rel):
        return latex_service.compile_tex(self.editor, rel)

    def organization(self):
        with self.lock:
            return organization_service.read(self.x)

    def save_organization(self, value, course_id=None):
        with self.lock:
            return organization_service.save(self.x, value, course_id)

    def reset_course_organization(self, course_id):
        with self.lock:
            organization_service.reset(self.x, course_id)

    def organize_plan(self, paths=None, options=None):
        with self.lock:
            out = reorganize_service.plan_paths(self.x, paths, options)
        out["model"] = self.ai.target("ask")
        return out

    def organize_apply(self, body):
        with self.lock, self.x.conn:
            return reorganize_service.apply_all(self.x, body, self.layout)

    def organize_suggest(self, course_id, rels, options=None, scope=None):
        with self.lock:
            return reorganize_service.suggest(self.x, self.ai, course_id, rels, options, scope)

    def courses(self):
        with self.lock:
            added = sync_service.course_map(self.x)
            all_ = [dict(c) for c in self.x.courses.all()]
        root = self.x.root
        divided = bool(years.year_dirs(root))
        starts = [c["startdate"] for c in all_ if c["startdate"]]
        first = years.academic_year(min(starts)) if starts else None
        rows = []
        for c in all_:
            yr = years.year_of(c, first)
            name = self._folder_name(c)
            rows.append({"id": c["id"], "name": c["fullname"], "short": c["shortname"], "folder": c["folder_rel"] or "", "tracked": bool(c["tracked"]),
                         "added": str(c["id"]) in added, "start": c["startdate"], "year": yr,
                         "suggest": f"{years.year_folder(root, yr)}/{name}" if divided and yr else name})
        rows.sort(key=lambda r: (not r["tracked"], r["year"] or 99, r["name"].lower()))
        return {"courses": rows, "connected": self.x.moodle is not None, "years": divided}

    def _folder_name(self, info):

        import re
        from ..domain.years import module_dirs
        full, short = (info.get("fullname") or "").strip(), (info.get("shortname") or "").strip()
        code_re = re.compile(r"\b([A-Z]{3,6})\.?(\d{3})\b")
        m = code_re.search(short.upper()) or code_re.search(full.upper())
        title = full or short or f"Course {info.get('id')}"
        if m:
            title = re.sub(r"\b" + m.group(1) + r"\.?" + m.group(2) + r"\b", " ", title, flags=re.I)
        title = re.sub(r"[\(\[]\s*(?:\d{4}(?:\s*[/\-–]\s*\d{2,4})?|20\d\d\w*|AY[^\)\]]*|Y\d)\s*[\)\]]", " ", title)
        title = re.sub(r"\b20\d\d\s*[/\-–]\s*\d{2,4}\b", " ", title)
        title = re.sub(r'[\\/:*?"<>|]+', " ", title)
        title = re.sub(r"\s+", " ", title).strip(" -–_.,;")
        if not m:
            return (title or f"Course {info.get('id')}")[:120]
        names = [r.rsplit("/", 1)[-1] for r in module_dirs(self.x.root)]
        coded = [code_re.match(n.upper()) for n in names]
        dots = sum(1 for n, c in zip(names, coded) if c and "." in n[:c.end()])
        plain = sum(1 for n, c in zip(names, coded) if c and "." not in n[:c.end()])
        code = m.group(1) + ("" if plain > dots else ".") + m.group(2)
        return f"{code} {title}".strip()[:120] if title and title.upper() != code.upper() else code

    def add_all_courses(self):

        done, failed = [], []
        for c in self.courses()["courses"]:
            if c["tracked"]:
                continue
            try:
                done.append(self.add_course(str(c["id"]), c["suggest"]))
            except ValueError as e:
                failed.append({"id": c["id"], "name": c["name"], "error": str(e)})
        return {"added": done, "failed": failed}

    def add_course(self, ref, folder=""):

        import re
        from ..moodle import fetch
        from ..services.layout import LayoutError, clean_name
        m = re.search(r"[?&]id=(\d+)", str(ref)) or re.fullmatch(r"\s*(\d+)\s*", str(ref))
        if not m:
            raise ValueError("give the course's number or the address of its Moodle page (…/course/view.php?id=123)")
        cid = int(m.group(1))
        with self.lock:
            row = self.x.courses.get(cid)
        info = {"id": cid, "fullname": row["fullname"], "shortname": row["shortname"]} if row else None
        if info is None:
            if self.x.moodle is None:
                raise ValueError("sign in to Moodle first")
            try:
                got = fetch.fetch_courses_by_id(self.x.moodle, [cid])
            except Exception as e:
                raise ValueError(f"Moodle would not show course {cid}: {e}")
            if not got:
                raise ValueError(f"Moodle has no course {cid} that you can open")
            info = got[0]
        parts = [p.strip() for p in (folder or self._folder_name({**info, "id": cid})).replace("\\", "/").split("/")]
        try:
            parts = [clean_name(p) for p in parts]
        except LayoutError as e:
            raise ValueError(str(e))
        if any(p.startswith("_") for p in parts):
            raise ValueError("a module folder cannot start with an underscore")
        if len(parts) > 2 or (len(parts) == 2 and not years.YEAR_DIR.match(parts[0])):
            raise ValueError("use 'Folder' or 'Y1/Folder': a module folder sits in the study folder or inside a year folder (Y1, Year 2, …)")
        if len(parts) == 1 and years.YEAR_DIR.match(parts[0]):
            raise ValueError(f"'{parts[0]}' is a year folder: add the course's own folder after it, like {parts[0]}/Course name")
        name = "/".join(parts)
        with self.lock:
            taken = next((c for c in self.x.courses.tracked() if c["folder_rel"] == name and c["id"] != cid), None)
            if taken:
                raise ValueError(f"the folder '{name}' already belongs to {taken['fullname']}")
            added = sync_service.course_map(self.x)
            added[str(cid)] = name
            with self.x.conn:
                self.x.settings_repo.set(sync_service.COURSE_MAP, added)
                self.x.courses.upsert(info, name, True, self.x.ts())
            (self.x.root / name).mkdir(parents=True, exist_ok=True)
        return {"id": cid, "name": info.get("fullname") or "", "folder": name}

    def remove_course(self, cid):

        with self.lock:
            added = sync_service.course_map(self.x)
            if added.pop(str(int(cid)), None) is None:
                raise ValueError("that course was matched by its folder name, not added here: rename the folder or list the course under Sync > Courses to ignore")
            with self.x.conn:
                self.x.settings_repo.set(sync_service.COURSE_MAP, added)
                self.x.conn.execute("UPDATE courses SET tracked=0, folder_rel=NULL WHERE id=?", (int(cid),))
        return {"removed": int(cid)}

    def connections(self):

        from ..llm.providers import LLMError
        s, st = self.x.settings, self.setup.status()
        with self.lock:
            last = self.x.history.last_run("sync")
            site = self.x.settings_repo.get("site", {}) or {}
            tracked = len(self.x.courses.tracked())
        items = []
        if not st["site"]:
            m = ("todo", "No Moodle address yet", [])
        elif not (st["token"] or st["connected"]):
            m = ("todo", "Not signed in", [s.site_url])
        else:
            when = time.strftime("%d %b %H:%M", time.localtime(last["finished"])) if last else "never"
            m = ("warn" if self.scan_error else "ok", "Signed out: sign in again" if self.signed_out else "Last check failed" if self.scan_error else "Signed in",
                 [s.site_url, f"{tracked} course{'s' if tracked != 1 else ''} matched to folders", f"Last check: {when}"]
                 + ([f"Moodle {site['release']}"] if site.get("release") else []) + ([str(self.scan_error)] if self.scan_error else []))
        items.append({"id": "moodle", "role": "Source", "name": "Moodle", "state": m[0], "summary": m[1], "detail": m[2], "signed_out": self.signed_out, "site": st["site"]})
        items.append({"id": "folder", "role": "Storage", "name": "Study folder", "state": "ok" if st["root_ok"] else "todo",
                      "summary": "In use" if st["root_ok"] else ("Folder not found" if st["dest_root"] else "Not chosen yet"),
                      "detail": [str(to_host(st["dest_root"]))] if st["dest_root"] else [],
                      "docker": bool(os.environ.get("STUDYHALL_CONTAINER")), "home": any(str(c) == "/host" for c, _ in mounts())})
        try:
            p = self.ai.provider()
            llm = ("ok", "Ready", [p.destination])
        except LLMError as e:
            llm = ("off", "Not connected (optional)", [str(e)])
        items.append({"id": "model", "role": "Notes and assistant", "name": "AI model", "state": llm[0], "summary": llm[1], "detail": llm[2],
                      "api_key": st["api_key"], "claude_login": st["claude_login"], "claude_oauth": st["claude_token"], "provider": st["provider"], "tasks": self.model_rows()})
        try:
            from ..tts import providers as tts
            vcfg = addons_service.get(s).voice_cfg(s.tts, start=False)
            if vcfg is None:
                raise _AddonIdle()
            e = tts.make_engine(vcfg)
            fac, measured = self.ai.audio.factor(e)
            reach = None
            try:
                e.voices()
            except tts.TTSError as err:
                reach = str(err)
            voice = ("warn" if reach else "ok", "Not reachable" if reach else "Ready", ([reach] if reach else []) + [e.destination, f"Voice {self.ai.audio.cfg()['voice']}, speed {self.ai.audio.cfg()['speed']}"]
                     + ([f"Speed: {fac:.2f} s per second of audio"] if measured else ["Speed not measured yet: press Test voice"]))
        except _AddonIdle:
            voice = ("ok", "Ready", ["Kokoro add-on on this computer: starts when audio is made", f"Voice {self.ai.audio.cfg()['voice']}, speed {self.ai.audio.cfg()['speed']}"])
        except tts.TTSError as e:
            voice = ("off", "Not set up (optional)", [str(e)])
        items.append({"id": "voice", "role": "Audio guides", "name": "Voice", "state": voice[0], "summary": voice[1], "detail": voice[2]})
        items.append({"id": "calendar", "role": "Calendar", "name": "Calendar feed", "state": "ok", "summary": "Available while the app runs",
                      "detail": ["Deadlines and your own events as an iCalendar feed."], "path": f"/calendar.ics?k={self.ics_key()}"})
        return {"items": items, "home": str(s.home), "config_path": str(s.config_path)}

    def model_rows(self):

        from .. import config
        llm = self.x.settings.llm or {}
        rows = []
        for scope, task, label in config.model_scopes():
            raw = ((llm.get("tasks") or {}).get(task) or {}) if task else llm
            cmd = raw.get("command") or []
            rows.append({"scope": scope, "task": task, "label": label, "provider": raw.get("provider") or "", "model": raw.get("model") or "",
                         "base_url": raw.get("base_url") or "", "command": cmd if isinstance(cmd, str) else config.join_args(cmd),
                         "local": raw.get("local") is True, "timeout": raw.get("timeout") if isinstance(raw.get("timeout"), int) else "",
                         "thinking": {True: "on", False: "off"}.get(raw.get("thinking"), ""),
                         "cap_output": {True: "on", False: "off"}.get(raw.get("cap_output"), ""), "target": self.ai.target(task)})
        return rows

    def ics_key(self):
        with self.lock, self.x.conn:
            key = self.x.settings_repo.get("ics_key")
            if not key:
                key = secrets.token_urlsafe(18)
                self.x.settings_repo.set("ics_key", key)
            return key

    def ics(self):
        with self.lock:
            return ics_service.build_ics(self.x.deadlines.all_for_ics(), events=self.x.events.all_for_ics()).encode("utf-8")
