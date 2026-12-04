
import json
import os
import shlex
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

from helpers import PDF, close_env, fake_claude_bin, fake_command, make_env
from studyhall.host.bridge import HostBridge
from studyhall.services.sync import run_sync
from studyhall.web.app import App
from studyhall.web import server

NOW, DAY = 1_800_000_000, 86400


def test_external_editor_opens_supported_files_and_rejects_others(tmp_path):
    class OpenApp(App):
        @property
        def editor(self):
            return type("Resolver", (), {"resolve": lambda _, rel: tmp_path / rel})()

    opened = []
    app = OpenApp.__new__(OpenApp)
    app.bridge = type("Bridge", (), {"open": lambda _, path: opened.append(path)})()
    app.open_external("file.PDF")
    assert opened == [tmp_path / "file.PDF"]
    with pytest.raises(ValueError, match="not opened from here"):
        app.open_external("notes.tex")
    assert opened == [tmp_path / "file.PDF"]


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(fake_claude_bin(tmp_path / "fake-claude")) + os.pathsep + os.environ.get("PATH", ""))
    env = make_env(tmp_path)
    env.mock.add_file(7, 1, 100, "Workshop 1.pdf", PDF)
    env.mock.add_file(7, 1, 101, "01 Intro.pdf", PDF + b"y")
    env.mock.assignments[7] = [{"id": 11, "cmid": 301, "course": 7, "name": "CW1", "duedate": NOW + DAY}]
    env.mock.forums = [{"id": 61, "course": 7, "type": "news"}]
    env.mock.discussions = {61: [{"discussion": 5001, "subject": "Hi", "message": "<p>Hello</p><script>alert(1)</script><b>there</b>",
                                  "created": NOW, "modified": NOW}]}
    app, srv = server.make_server(env.ctx, bridge=HostBridge(tmp_path / "trash"))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    app.refresh()
    env.app, env.srv, env.port, env.trash = app, srv, server.Handler.port, tmp_path / "trash"
    yield env
    srv.shutdown()
    srv.server_close()
    close_env(env)


def req(env, path, body=None, token=True, host=None, method=None, page=None):
    headers = {}
    if page:
        headers["X-Page"] = page
    if token is True:
        headers["X-Token"] = env.app.token
    elif token:
        headers["X-Token"] = token
    if host is not None:
        headers["Host"] = host
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(f"http://127.0.0.1:{env.port}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if resp.headers.get_content_type() == "application/json" else raw)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def wait_job(env):
    for _ in range(100):
        s, j = req(env, "/api/job?since=0")
        if not j["running"]:
            return j
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def tree_files(node, out=None):
    out = [] if out is None else out
    for k in node.get("kids", []):
        (tree_files(k, out) if k["type"] == "dir" else out.append(k))
    return out


def test_api_rejects_missing_or_wrong_token_and_bad_host(web):
    assert req(web, "/api/tree", token=False)[0] == 403
    assert req(web, "/api/tree", token="nope")[0] == 403
    assert req(web, "/api/tree", host="evil.example")[0] == 403
    assert req(web, "/api/refresh", {}, token=False)[0] == 403
    assert req(web, "/api/tree")[0] == 200


def test_page_needs_the_run_token_and_is_not_cached(web):
    assert req(web, "/", token=False)[0] == 403
    s, body = req(web, f"/?t={web.app.token}", token=False)
    assert s == 200 and b"Studyhall" in body


def test_front_end_modules_are_served_under_the_same_strict_csp(web):
    import re
    static = server.STATIC
    mods = sorted(static.glob("ui/**/*.js")) + sorted(static.glob("vendor/*.js"))
    assert mods and (static / "vendor" / "LICENSE-preact.txt").is_file() and (static / "vendor" / "LICENSE-htm.txt").is_file()
    for f in mods + [static / "store.js"]:
        s, body = req(web, "/static/" + f.relative_to(static).as_posix(), token=False)
        assert s == 200 and body == f.read_bytes(), f
        for imp in re.findall(r"""(?:from|import)\s*['"]([^'"]+)['"]""", f.read_text(encoding="utf-8")):
            assert imp.startswith("./") or imp.startswith("../"), (f, imp)
            assert (f.parent / imp).resolve().is_file(), (f, imp)
        assert not re.search(r"\beval\(|new Function", f.read_text(encoding="utf-8")), f
    for bad in ("/static/vendor/../core.js", "/static/ui/a/b/c.js", "/static/vendor/LICENSE-preact.txt", "/static/ui/../../server.py"):
        assert req(web, bad, token=False)[0] in (403, 404), bad
    assert "script-src 'self';" in server.CSP and "unsafe" not in server.CSP


def test_tree_shows_new_files_at_future_folders(web):
    s, t = req(web, "/api/tree")
    files = {f["name"]: f for f in tree_files(t["root"])}
    assert files["Workshop 1.pdf"]["status"] == "new" and files["Workshop 1.pdf"]["rel"] == "CSCI.999 Test Module/Workshops/Workshop 1.pdf"
    assert t["totals"]["new"] == 2 and t["scan_error"] is None


def test_tree_orders_folders_as_people_read_them(web):
    for name in ["Week 10", "week 2", "Week 1", "Appendix", "notes"]:
        (web.root / "Order" / name).mkdir(parents=True)
    (web.root / "Order" / "a.txt").write_text("x")
    order = next(k for k in req(web, "/api/tree")[1]["root"]["kids"] if k["name"] == "Order")
    assert [k["name"] for k in order["kids"]] == ["Appendix", "notes", "Week 1", "week 2", "Week 10", "a.txt"]


def test_download_selected_only_then_ignore(web):
    key = next(f["key"] for f in tree_files(req(web, "/api/tree")[1]["root"]) if f["name"] == "Workshop 1.pdf")
    s, r = req(web, "/api/download", {"keys": [key]})
    assert s == 200
    wait_job(web)
    assert (web.folder / "Workshops" / "Workshop 1.pdf").exists() and not (web.folder / "Lectures").exists()
    files = {f["name"]: f for f in tree_files(req(web, "/api/tree")[1]["root"])}
    assert files["Workshop 1.pdf"]["status"] == "downloaded" and files["01 Intro.pdf"]["status"] == "new"
    k2 = files["01 Intro.pdf"]["key"]
    assert req(web, "/api/ignore", {"keys": [k2]})[1] == {"ignored": 1}
    assert {f["name"]: f for f in tree_files(req(web, "/api/tree")[1]["root"])}["01 Intro.pdf"]["status"] == "ignored"


def test_delete_moves_one_regular_file_to_trash(web):
    p = web.folder / "Misc" / "mine.txt"
    p.parent.mkdir()
    p.write_text("x")
    s, r = req(web, "/api/delete", {"rel": "CSCI.999 Test Module/Misc/mine.txt"})
    assert s == 200 and not p.exists() and (web.trash / "mine.txt").exists()


def test_delete_refuses_traversal_directories_and_symlinks(web):
    outside = web.root.parent / "outside.txt"
    outside.write_text("keep me")
    assert req(web, "/api/delete", {"rel": "../outside.txt"})[0] == 400
    assert req(web, "/api/delete", {"rel": "CSCI.999 Test Module"})[0] == 400
    link = web.folder / "link.txt"
    link.symlink_to(outside)
    assert req(web, "/api/delete", {"rel": "CSCI.999 Test Module/link.txt"})[0] == 400
    assert outside.read_text() == "keep me" and link.is_symlink()


def test_text_extraction_has_no_endpoint_of_its_own(web):

    for path in ("/api/read", "/api/ai/read", "/api/ai/folders", "/api/pdf/text"):
        assert req(web, path, {"rel": "CSCI.999 Test Module", "rels": [], "module": "CSCI.999 Test Module"}, page="ai")[0] == 404, path
    assert "read_ready" not in req(web, "/api/tree")[1]


def test_deadlines_endpoint_and_flags(web):
    s, d = req(web, "/api/deadlines")
    (item,) = [i for i in d["items"] if i["title"] == "CW1"]
    assert item["course"] == "CSCI.999" and item["status"] == "open" and not item["overdue"]
    assert req(web, "/api/deadline", {"id": item["id"], "done": True})[0] == 200
    assert req(web, "/api/deadline", {"id": "nope", "done": True})[0] == 400
    assert req(web, "/api/deadline", {"id": item["id"], "evil": 1})[1] == {"ok": True}
    assert [i for i in req(web, "/api/deadlines")[1]["items"] if i["title"] == "CW1"][0]["done"] is True


def test_overdue_deadline_counted_on_dashboard_and_badge_is_listed_and_clears_when_done(web, monkeypatch):
    (item,) = [i for i in req(web, "/api/deadlines")[1]["items"] if i["title"] == "CW1"]
    monkeypatch.setattr(web.ctx, "ts", lambda: item["due_ts"] + 10 * 86400)
    listed = [i for i in req(web, "/api/deadlines")[1]["items"] if i["title"] == "CW1"]
    assert listed and listed[0]["overdue"] is True
    assert req(web, "/api/badges")[1]["overdue"] == 1
    assert [d["title"] for d in req(web, "/api/digest")[1]["overdue"]] == ["CW1"]
    assert req(web, "/api/deadline", {"id": item["id"], "done": True})[0] == 200
    assert req(web, "/api/badges")[1]["overdue"] == 0 and req(web, "/api/digest")[1]["overdue"] == []


def test_done_deadline_is_not_overdue_after_its_due_date(web, monkeypatch):
    (item,) = [i for i in req(web, "/api/deadlines")[1]["items"] if i["title"] == "CW1"]
    monkeypatch.setattr(web.ctx, "ts", lambda: item["due_ts"] + 86400)
    assert [i for i in req(web, "/api/deadlines")[1]["items"] if i["title"] == "CW1"][0]["overdue"] is True
    assert req(web, "/api/deadline", {"id": item["id"], "done": True})[0] == 200
    assert [i for i in req(web, "/api/deadlines")[1]["items"] if i["title"] == "CW1"][0]["overdue"] is False


def test_announcements_are_served_as_plain_text_only(web):
    s, a = req(web, "/api/announcements")
    (item,) = a["items"]
    assert "<" not in item["text"] and "alert(1)" not in item["text"] and "Hello" in item["text"] and "there" in item["text"]
    assert req(web, "/api/announcements/read", {"ids": [5001]})[0] == 200
    assert req(web, "/api/announcements")[1]["items"][0]["read"] is True


def test_history_endpoint(web):
    s, h = req(web, "/api/history")
    kinds = {i["kind"] for i in h["items"]}
    assert {"new_file", "deadline_new", "announcement"} <= kinds


def test_calendar_feed_needs_its_own_key_and_host_check(web):
    assert req(web, "/calendar.ics?k=wrong", token=False)[0] == 403
    s, link = req(web, "/api/ics-link")
    s, body = req(web, link["path"], token=False)
    assert s == 200 and b"BEGIN:VCALENDAR" in body and b"CW1" in body
    assert req(web, link["path"], token=False, host="evil.example")[0] == 403
    assert req(web, "/api/ics-link")[1] == link


def test_refresh_job_reports_failure_when_token_is_bad(web):
    from studyhall.moodle.client import Moodle
    web.ctx.moodle = Moodle(web.mock.base, "wrong")
    req(web, "/api/refresh", {})
    wait_job(web)
    s, t = req(web, "/api/tree")
    assert "invalidtoken" in t["scan_error"]
    assert t["totals"]["new"] == 2
    assert req(web, "/api/badges")[1]["signed_out"] is True
    moodle = next(c for c in req(web, "/api/connections")[1]["items"] if c["id"] == "moodle")
    assert moodle["signed_out"] and moodle["summary"] == "Signed out: sign in again"


def test_setup_lists_universities_and_says_whether_it_runs_in_the_desktop_app(web, monkeypatch):
    st = req(web, "/api/setup")[1]
    assert st["desktop"] is False and not st["pending"]
    assert any(u["name"] == "Lancaster University" for u in st["universities"])
    monkeypatch.setenv("STUDYHALL_DESKTOP", "1")
    assert req(web, "/api/setup")[1]["desktop"] is True


def test_quit_stops_the_server(web):
    assert req(web, "/api/quit", {})[1] == {"stopped": True, "clean": True}
    time.sleep(0.5)
    with pytest.raises(Exception):
        req(web, "/api/tree")



NEW_GET = ["/api/badges", "/api/digest", "/api/tracker", f"/api/calendar?from={NOW}&to={NOW + 30 * DAY}", "/api/file?rel=x.md", "/api/raw?rel=x.pdf"]


@pytest.mark.parametrize("path", NEW_GET)
def test_new_get_endpoints_need_the_token_and_host(web, path):
    assert req(web, path, token=False)[0] == 403
    assert req(web, path, token="wrong")[0] == 403
    assert req(web, path, host="evil.example.com")[0] == 403


@pytest.mark.parametrize("path", ["/api/reviewed", "/api/events", "/api/events/update", "/api/events/delete", "/api/digest/seen",
                                  "/api/file/save", "/api/file/new"])
def test_new_post_endpoints_need_the_token(web, path):
    assert req(web, path, {}, token=False)[0] == 403


def test_badges_digest_tracker_overview(web):
    s, b = req(web, "/api/badges")
    assert s == 200 and b["new_files"] == 2 and b["unread"] == 1 and b["running"] is False
    s, d = req(web, "/api/digest")
    assert s == 200 and d["files"]["new"] == 2 and d["announcements"]["items"][0]["text"] == "Hello\nthere"
    s, t = req(web, "/api/tracker")
    assert s == 200 and t["courses"][0]["short"] == "CSCI.999"


def test_reviewed_flow_over_http_marks_only_downloaded_files(web):
    keys = [k for k in web.ctx.pending]
    assert req(web, "/api/reviewed", {"keys": keys, "on": True}) == (200, {"changed": 0})
    req(web, "/api/download", {"keys": keys})
    wait_job(web)
    s, out = req(web, "/api/reviewed", {"keys": keys, "on": True})
    assert (s, out["changed"]) == (200, 2)
    s, t = req(web, "/api/tracker")
    assert t["courses"][0]["reviewed"] == 2
    s, out = req(web, "/api/reviewed", {"week": {"course": 7, "section": 1}, "on": False})
    assert out["changed"] == 2
    s, tree = req(web, "/api/tree")
    assert tree["totals"]["downloaded"] == 2


def test_calendar_and_event_crud_over_http(web):
    s, out = req(web, "/api/events", {"title": "Study", "start": NOW + DAY, "end": NOW + DAY + 3600, "course_id": 7})
    assert s == 200
    eid = out["id"]
    s, c = req(web, f"/api/calendar?from={NOW}&to={NOW + 30 * DAY}")
    assert [(i["type"], i["title"]) for i in c["items"]] == [("deadline", "CW1"), ("event", "Study")] or \
        [(i["type"], i["title"]) for i in c["items"]] == [("event", "Study"), ("deadline", "CW1")]
    assert req(web, "/api/events/update", {"id": eid, "title": "Study more"})[0] == 200
    assert req(web, "/api/events", {"title": "", "start": NOW})[0] == 400
    assert req(web, "/api/events/delete", {"id": eid})[0] == 200
    assert req(web, "/api/events/delete", {"id": eid})[0] == 400
    assert req(web, f"/api/calendar?from={NOW}&to={NOW - 5}")[0] == 400
    s, ics = req(web, f"/api/ics-link")
    s, body = req(web, ics["path"], token=False)
    assert s == 200 and b"CW1" in body


def test_editor_endpoints_open_save_conflict_new_and_escape(web):
    f = web.folder / "Workshops"
    f.mkdir()
    (f / "w.md").write_text("one\n")
    s, r = req(web, "/api/file?rel=CSCI.999%20Test%20Module/Workshops/w.md")
    assert s == 200 and r["text"] == "one\n" and r["editable"]
    rel = r["rel"]
    s, saved = req(web, "/api/file/save", {"rel": rel, "text": "two\n", "sha": r["sha"], "eol": r["eol"]})
    assert s == 200 and (f / "w.md").read_text() == "two\n"
    s, bad = req(web, "/api/file/save", {"rel": rel, "text": "three\n", "sha": r["sha"]})
    assert s == 409 and bad["conflict"] and (f / "w.md").read_text() == "two\n"
    assert req(web, "/api/file/save", {"rel": rel, "text": "three\n", "sha": r["sha"], "force": True})[0] == 200
    s, n = req(web, "/api/file/new", {"rel": "CSCI.999 Test Module/Notes/new.md", "text": "# n\n"})
    assert s == 200 and (web.folder / "Notes" / "new.md").read_text() == "# n\n"
    assert req(web, "/api/file/new", {"rel": "CSCI.999 Test Module/Notes/new.md"})[0] == 400
    for evil in ("../x.md", "/etc/passwd", ""):
        assert req(web, f"/api/file?rel={evil}")[0] == 400
        assert req(web, "/api/file/save", {"rel": evil, "text": "x", "sha": ""})[0] == 400
    assert req(web, "/api/file/new", {"rel": "../escape.md"})[0] == 400


def test_raw_preview_is_sandboxed(web):
    (web.folder / "a.pdf").write_bytes(PDF)
    r = urllib.request.Request(f"http://127.0.0.1:{web.port}/api/raw?rel=CSCI.999 Test Module/a.pdf".replace(" ", "%20"),
                               headers={"X-Token": web.app.token})
    with urllib.request.urlopen(r) as resp:
        assert resp.headers["Content-Type"] == "application/pdf" and resp.headers["Content-Security-Policy"] == "sandbox"
        assert resp.headers["X-Content-Type-Options"] == "nosniff" and resp.read() == PDF
    assert req(web, "/api/raw?rel=CSCI.999%20Test%20Module/a.md")[0] == 400


def test_announcements_can_be_marked_read_and_unread(web):
    s, a = req(web, "/api/announcements")
    aid = a["items"][0]["id"]
    assert req(web, "/api/announcements/read", {"ids": [aid]})[0] == 200
    assert req(web, "/api/announcements")[1]["items"][0]["read"] is True
    req(web, "/api/announcements/read", {"ids": [aid], "read": False})
    assert req(web, "/api/announcements")[1]["items"][0]["read"] is False
    assert req(web, "/api/digest")[1]["text"].startswith("Digest, ")



FOLDER = "CSCI.999 Test Module"


def test_organise_endpoints_need_the_token(web):
    for path in ("/api/fs/mkdir", "/api/fs/move", "/api/fs/rename", "/api/fs/rmdir", "/api/fs/undo", "/api/fs/subdivide", "/api/place",
                 "/api/retarget"):
        assert req(web, path, {}, token=False)[0] == 403
        assert req(web, path, {}, token="wrong")[0] == 403
    assert req(web, "/api/alloc", token=False)[0] == 403


def test_alloc_lists_moodle_files_with_state(web):
    code, a = req(web, "/api/alloc")
    assert code == 200 and {f["name"]: f["status"] for f in a["files"]} == {"Workshop 1.pdf": "new", "01 Intro.pdf": "new"}
    assert a["courses"][0]["folder"] == FOLDER and all(f["key"] and f["folder"] for f in a["files"])


def test_mkdir_move_rename_undo_over_http(web):
    assert req(web, "/api/fs/mkdir", {"rel": f"{FOLDER}/Research"})[0] == 200
    assert req(web, "/api/fs/mkdir", {"rel": f"{FOLDER}/Research"})[0] == 400
    (web.folder / "n.txt").write_text("n")
    code, out = req(web, "/api/fs/move", {"rels": [f"{FOLDER}/n.txt"], "dir": f"{FOLDER}/Research"})
    assert code == 200 and out["moved"][0]["to"] == f"{FOLDER}/Research/n.txt" and (web.folder / "Research" / "n.txt").exists()
    code, out2 = req(web, "/api/fs/rename", {"rel": f"{FOLDER}/Research/n.txt", "name": "m.txt"})
    assert code == 200 and (web.folder / "Research" / "m.txt").exists()
    code, back = req(web, "/api/fs/undo", {"moved": out2["moved"]})
    assert code == 200 and (web.folder / "Research" / "n.txt").exists()
    assert req(web, "/api/fs/move", {"rels": [f"{FOLDER}/Research/n.txt"], "dir": "../../etc"})[0] == 400
    assert req(web, "/api/fs/rename", {"rel": f"{FOLDER}/Research/n.txt", "name": "../x"})[0] == 400
    assert req(web, "/api/fs/rmdir", {"rel": FOLDER})[0] == 400
    code, t = req(web, "/api/tree")
    assert code == 200


def test_subdivide_dry_run_changes_nothing(web):
    (web.folder / "Lectures").mkdir()
    (web.folder / "Lectures" / "Lecture 2 intro.pdf").write_bytes(PDF)
    code, plan = req(web, "/api/fs/subdivide", {"rel": f"{FOLDER}/Lectures", "dry": True})
    assert code == 200 and plan["weeks"][0]["week"] == 2 and (web.folder / "Lectures" / "Lecture 2 intro.pdf").exists()
    code, done = req(web, "/api/fs/subdivide", {"rel": f"{FOLDER}/Lectures"})
    assert code == 200 and (web.folder / "Lectures" / "Week 02" / "Lecture 2 intro.pdf").exists() and done["created"]


def test_place_over_http_downloads_into_the_chosen_folder(web):
    _, a = req(web, "/api/alloc")
    key = next(f["key"] for f in a["files"] if f["name"] == "Workshop 1.pdf")
    code, j = req(web, "/api/place", {"keys": [key], "dir": f"{FOLDER}/Research"})
    assert code == 200
    for _ in range(100):
        _, st = req(web, "/api/job?since=0")
        if not st["running"]:
            break
        time.sleep(0.1)
    assert (web.folder / "Research" / "Workshop 1.pdf").exists()
    assert req(web, "/api/place", {"keys": [key], "dir": "../x"})[0] == 400
    assert req(web, "/api/place", {"keys": [], "dir": "x"})[0] == 400


def test_open_with_system_program_is_limited_to_documents(web):
    opened = []
    web.app.bridge.open = lambda p: opened.append(p.name)
    (web.folder / "Notes").mkdir()
    (web.folder / "Notes" / "a.docx").write_bytes(b"x")
    (web.folder / "Notes" / "run.command").write_bytes(b"x")
    assert req(web, "/api/open", {"rel": f"{FOLDER}/Notes/a.docx"})[0] == 200 and opened == ["a.docx"]
    assert req(web, "/api/open", {"rel": f"{FOLDER}/Notes/run.command"})[0] == 400
    assert req(web, "/api/open", {"rel": "../x.pdf"})[0] == 400
    assert req(web, "/api/open", {"rel": "x"}, token=False)[0] == 403


def test_preview_shows_a_moodle_file_without_saving_anything(web):
    web.mock.add_file(7, 2, 200, "Notes 2.txt", b"plain notes\n")
    web.app.refresh()
    _, a = req(web, "/api/alloc")
    key = next(f["key"] for f in a["files"] if f["name"] == "Workshop 1.pdf")
    tkey = next(f["key"] for f in a["files"] if f["name"] == "Notes 2.txt")
    before = sorted(p.name for p in web.root.rglob("*"))
    code, data = req(web, "/api/preview?key=" + urllib.parse.quote(key))
    assert code == 200 and data.startswith(b"%PDF")
    code, txt = req(web, "/api/preview?key=" + urllib.parse.quote(tkey))
    assert code == 200 and txt == b"plain notes\n"
    assert sorted(p.name for p in web.root.rglob("*")) == before
    assert not list((web.home / "tmp" / "preview").glob("*"))
    _, a2 = req(web, "/api/alloc")
    assert {f["name"]: f["status"] for f in a2["files"]}["Workshop 1.pdf"] == "new"
    assert req(web, "/api/preview?key=nope")[0] == 400
    web.mock.add_file(7, 2, 201, "pic.xyz", b"data")
    web.app.refresh()
    _, a3 = req(web, "/api/alloc")
    xkey = next(f["key"] for f in a3["files"] if f["name"] == "pic.xyz")
    assert req(web, "/api/preview?key=" + urllib.parse.quote(xkey))[0] == 400
    assert req(web, "/api/preview?key=" + urllib.parse.quote(key), token=False)[0] == 403
    web.app.preview_dir.mkdir(parents=True, exist_ok=True)
    (web.app.preview_dir / "left.pdf").write_bytes(b"x")
    web.app.clean_previews()
    assert not web.app.preview_dir.exists()


def test_page_answers_while_the_first_check_is_still_running(web, monkeypatch):
    from studyhall.moodle.client import Moodle
    real = Moodle.call

    def slow(self, fn, **p):
        time.sleep(0.4)
        return real(self, fn, **p)
    monkeypatch.setattr(Moodle, "call", slow)
    t0 = time.time()
    s, j = req(web, "/api/refresh", {})
    assert s == 200
    seen = []
    for _ in range(4):
        t1 = time.time()
        s, b = req(web, "/api/badges")
        seen.append((s, b["syncing"], time.time() - t1))
        s, _ = req(web, "/api/tree")
        assert s == 200
        time.sleep(0.1)
    assert all(x[0] == 200 and x[2] < 0.35 for x in seen), seen
    assert any(x[1] for x in seen)
    deadline = time.time() + 30
    while time.time() < deadline:
        s, st = req(web, "/api/job?since=0")
        if not st["running"]:
            break
        time.sleep(0.1)
    assert not st["running"] and not st["error"], st
    assert req(web, "/api/badges")[1]["syncing"] is False


def test_web_token_is_stable_between_runs(tmp_path):
    from studyhall.config import Settings
    s = Settings(home=tmp_path)
    t1 = server._web_token(s)
    assert t1 == server._web_token(s) and len(t1) >= 20 and s.port == 8765
    assert os.name == "nt" or (tmp_path / "web_token").stat().st_mode & 0o077 == 0


def test_create_notes_for_picked_file_plans_then_runs(web, tmp_path):
    body = json.dumps({"result": "# Notes\nbody", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 5, "output_tokens": 3}})
    (tmp_path / "out.json").write_text(body)
    fake = fake_command(tmp_path / "claude", out=tmp_path / "out.json")
    web.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(fake)}
    mod = next(d for d in web.ctx.root.iterdir() if d.is_dir())
    src = mod / "Lectures" / "01 Intro.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("Some lecture text about compilers.")
    rel = src.relative_to(web.ctx.root).as_posix()
    s, plan = req(web, "/api/ai/plan", {"module": mod.name, "rels": [rel]}, page="ai")
    assert s == 200 and plan["runnable"] == 1 and "claude command" in plan["to"]
    assert not (mod / "Notes").exists()
    s, _ = req(web, "/api/ai/notes", {"module": mod.name, "rels": [rel]}, page="ai")
    assert s == 200
    j = wait_job(web)
    assert (mod / "Notes" / "Lectures" / "Week 01.md").exists(), str(req(web, '/api/job?since=0')[1])
    assert "body" in (mod / "Notes" / "Lectures" / "Week 01.md").read_text()
    s, plan2 = req(web, "/api/ai/plan", {"module": mod.name, "rels": [rel]}, page="ai")
    assert plan2["runnable"] == 0
    assert req(web, "/api/ai/plan", {"module": mod.name, "rels": ["../x"]}, page="ai")[0] == 400


def test_notes_plan_stops_at_claude_plan_limit(web, tmp_path):
    import time as _t
    reset = int(web.ctx.clock()) + 3600
    ev = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "rateLimitType": "five_hour", "overageStatus": "rejected",
          "unifiedWindows": {"five_hour": {"utilization": 0.93, "resetsAt": reset, "status": "allowed"}, "seven_day": {"utilization": 0.2, "resetsAt": reset + 9999, "status": "allowed"}}}}
    res = {"type": "result", "result": "ok", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}
    (tmp_path / "out.txt").write_text(json.dumps(ev) + "\n" + json.dumps(res) + "\n")
    fake = fake_command(tmp_path / "claude", out=tmp_path / "out.txt")
    web.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(fake)}
    mod = next(d for d in web.ctx.root.iterdir() if d.is_dir())
    src = mod / "Lectures" / "02 More.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("text " * 50)
    rel = src.relative_to(web.ctx.root).as_posix()
    s, plan = req(web, "/api/ai/plan", {"module": mod.name, "rels": [rel]}, page="ai")
    assert "93%" in plan["limit_problem"] and plan["usage"]["five_hour"]["util"] == 0.93 and plan["usage"]["overage"] == "rejected"
    web.ctx.settings.llm["stop_at"] = 0.95
    s, plan = req(web, "/api/ai/plan", {"module": mod.name, "rels": [rel]}, page="ai")
    assert plan["limit_problem"] is None


def test_llm_endpoints_only_answer_to_the_ai_page(web):
    for path in sorted(server.Handler.LLM_PATHS):
        s, r = req(web, path, {"module": "x", "question": "q"})
        assert s == 403 and "AI page" in r["error"], path
    assert req(web, "/api/ai/state", {}, page="ai")[0] == 200



    page_of = {"ai.js": "ai", "editor.js": "study", "settings.js": "settings", "organize.js": "files"}
    allowed = {f: {p for p, pages in server.Handler.LLM_ALLOW.items() if page in pages} for f, page in page_of.items()}
    assert allowed == {"ai.js": set(server.Handler.LLM_PATHS) - {"/api/setup/claude-test", "/api/organize/suggest"},
                       "organize.js": {"/api/organize/suggest"},
                       "editor.js": {"/api/ai/chat", "/api/ai/plan", "/api/ai/notes", "/api/ai/audio/script", "/api/ai/audio/speak"},
                       "settings.js": {"/api/ai/check", "/api/ai/tts/check", "/api/setup/claude-test"}}
    for f in [*server.STATIC.glob("*.js"), *server.STATIC.glob("ui/**/*.js")]:
        txt = f.read_text(encoding="utf-8")
        named = {p for p in server.Handler.LLM_PATHS if p in txt}
        assert named <= allowed.get(f.name, set()), (f.name, named)

    for path, pages in server.Handler.LLM_ALLOW.items():
        for page in {"ai", "study", "settings", "chat", "files"} - pages:
            assert req(web, path, {"module": "x", "question": "q", "messages": []}, page=page)[0] == 403, (path, page)
    assert req(web, "/api/ai/chat", {"messages": [{"role": "user", "text": "x"}]}, page="settings")[0] == 403


def test_ai_prompts_files_and_ask(web, tmp_path):
    s, st = req(web, "/api/ai/state", {}, page="ai")
    assert {p["name"] for p in st["prompts"]} >= {"lecture_notes", "study_guide"} and st["modules"]
    mod = st["modules"][0]
    p = next(x for x in st["prompts"] if x["name"] == "lecture_notes")
    assert req(web, "/api/ai/prompt", {"name": "lecture_notes", "text": "no placeholder"}, page="ai")[0] == 400
    s, r = req(web, "/api/ai/prompt", {"name": "lecture_notes", "text": p["text"] + "\nAlways end with a joke."}, page="ai")
    assert next(x for x in r["prompts"] if x["name"] == "lecture_notes")["custom"] is True
    s, r = req(web, "/api/ai/prompt", {"name": "lecture_notes", "text": None}, page="ai")
    assert next(x for x in r["prompts"] if x["name"] == "lecture_notes")["custom"] is False
    src = web.ctx.root / mod / "Lectures" / "x.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("The answer is 42.")
    assert f"{mod}/Lectures/x.txt" in req(web, "/api/ai/files", {"module": mod})[1]["files"]
    body = json.dumps({"result": "It says 42.", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 9, "output_tokens": 4}})
    (tmp_path / "o.json").write_text(body)
    fake = fake_command(tmp_path / "claude", out=tmp_path / "o.json", stdin_to=tmp_path / "stdin.txt")
    web.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(fake)}
    s, r = req(web, "/api/ai/ask", {"question": "What is the answer?", "rels": [f"{mod}/Lectures/x.txt"]}, page="ai")
    assert s == 200 and r["answer"] == "It says 42." and r["files"] == ["x.txt"]
    sent = (tmp_path / "stdin.txt").read_text(encoding="utf-8")
    assert "The answer is 42." in sent and "What is the answer?" in sent
    assert req(web, "/api/ai/ask", {"question": "", "rels": []}, page="ai")[0] == 400

    chat = {"messages": [{"role": "user", "text": "Summarise."}, {"role": "assistant", "text": "It is about 42."}, {"role": "user", "text": "Now tidy my notes."}],
            "rels": [f"{mod}/Lectures/x.txt"], "snippets": [{"label": "Selection from draft.md", "text": "my rough notes"}, {"label": "empty", "text": "  "}]}
    assert req(web, "/api/ai/chat", chat)[0] == 403 and req(web, "/api/ai/chat", chat, page="files")[0] == 403
    s, r = req(web, "/api/ai/chat", chat, page="study")
    assert s == 200 and r["answer"] == "It says 42." and r["context"] == ["Selection from draft.md", "FILE: x.txt"]
    sent = (tmp_path / "stdin.txt").read_text(encoding="utf-8")
    assert "my rough notes" in sent and "The answer is 42." in sent and "Assistant: It is about 42." in sent and sent.rstrip().endswith("Student: Now tidy my notes.")
    assert req(web, "/api/ai/chat", {"messages": [{"role": "assistant", "text": "hi"}]}, page="study")[0] == 400
    assert req(web, "/api/ai/chat", {"messages": [{"role": "user", "text": "x"}], "rels": ["../secret.txt"]}, page="study")[0] == 400


def _free_port():
    import socket
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0))
        return k.getsockname()[1]


def test_address_is_printed_even_when_the_first_check_is_slow(tmp_path, monkeypatch, capsys):

    env = make_env(tmp_path)
    monkeypatch.setattr(server.App, "refresh", lambda self, what=None: time.sleep(0.6))
    monkeypatch.setattr(server.ThreadingHTTPServer, "serve_forever", lambda self, *a, **k: time.sleep(0.2))
    port = _free_port()
    try:
        server.run(env.ctx, port=port, open_browser=False)
        out = capsys.readouterr().out
        assert f"http://127.0.0.1:{port}/?t=" in out and "GUI running at" in out
    finally:
        time.sleep(0.6)
        close_env(env)


def test_a_port_someone_else_listens_on_is_never_shared(tmp_path, monkeypatch, capsys):
    import socket
    env = make_env(tmp_path)
    monkeypatch.setattr(server.App, "refresh", lambda self, what=None: None)
    monkeypatch.setattr(server.ThreadingHTTPServer, "serve_forever", lambda self, *a, **k: None)
    other = socket.socket()
    other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    other.bind(("127.0.0.1", 0))
    other.listen(1)
    port = other.getsockname()[1]
    try:
        server.run(env.ctx, port=port, open_browser=False)
        out = capsys.readouterr().out
        assert "in use by another program" in out and f"127.0.0.1:{port}/" not in out and "GUI running at" in out
    finally:
        other.close()
        close_env(env)


def test_connections_lists_every_connector_with_its_state(web):
    assert req(web, "/api/connections", token=False)[0] == 403
    s, r = req(web, "/api/connections")
    by = {i["id"]: i for i in r["items"]}
    assert s == 200 and list(by) == ["moodle", "folder", "model", "voice", "calendar"]
    assert by["moodle"]["state"] == "ok" and by["moodle"]["summary"] == "Signed in" and any("1 course matched" in d for d in by["moodle"]["detail"])
    assert by["folder"]["state"] == "ok" and by["folder"]["detail"] == [str(web.root)]
    assert by["model"]["state"] in ("ok", "off") and by["voice"]["state"] == "off"
    assert by["calendar"]["path"].startswith("/calendar.ics?k=")
    assert not any("token" in k for i in r["items"] for k in i)
    web.ctx.settings.dest_root = web.root / "gone"
    assert {i["id"]: i for i in req(web, "/api/connections")[1]["items"]}["folder"]["state"] == "todo"
    assert req(web, "/api/ai/check", {}, page="files")[0] == 403
    assert req(web, "/api/ai/plan", {"module": "x"}, page="settings")[0] == 403


FAKE_CLI = [__import__("sys").executable, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "fake_cli.py")]


def test_a_model_per_task_over_http(web, tmp_path):

    log = tmp_path / "cli.jsonl"
    body = json.dumps({"result": "from claude", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 9, "output_tokens": 4}})
    fake = fake_command(tmp_path / "claude", out=body + "\n")
    cli = {"provider": "cli", "command": FAKE_CLI + ["{model}"], "model": "local-1", "local": True, "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "from the command"}}
    web.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(fake), "tasks": {"chat": cli, "guide": {"model": "sonnet"}}}
    s, st = req(web, "/api/ai/state", {}, page="ai")
    t = st["targets"]
    assert set(t) == {"notes", "guide", "audio_script", "chat", "ask", "vision"}
    assert (t["notes"]["provider"], t["notes"]["model"], t["notes"]["local"], t["notes"]["where"]) == ("claude_cli", "haiku", False, "sent to Anthropic")
    assert t["guide"]["model"] == "sonnet" and t["ask"] == {**t["notes"], "task": "ask"}
    assert (t["chat"]["provider"], t["chat"]["model"], t["chat"]["local"], t["chat"]["where"]) == ("cli", "local-1", True, "stays on this computer")
    assert req(web, "/api/ai/target", {"task": "chat"})[1] == t["chat"]
    assert not log.exists()

    s, r = req(web, "/api/ai/chat", {"messages": [{"role": "user", "text": "hello"}]}, page="study")
    assert s == 200 and r["answer"] == "from the command" and r["target"]["where"] == "stays on this computer"
    (run,) = [json.loads(ln) for ln in log.read_text().splitlines()]
    assert run["args"] == ["local-1"] and run["stdin"].endswith("Student: hello")
    assert req(web, "/api/ai/ask", {"question": "q?", "rels": []}, page="ai")[1]["answer"] == "from claude"

    s, r = req(web, "/api/ai/check", {"task": "chat"}, page="settings")
    assert s == 200 and r["target"]["model"] == "local-1" and len(log.read_text().splitlines()) == 2
    assert req(web, "/api/ai/check", {"task": "nope"}, page="settings")[0] == 400
    assert req(web, "/api/ai/check", {"task": "chat"}, page="files")[0] == 403

    mod = next(d for d in web.ctx.root.iterdir() if d.is_dir())
    (mod / "Lectures").mkdir(exist_ok=True)
    (mod / "Lectures" / "01 Intro.txt").write_text("text " * 50)
    s, plan = req(web, "/api/ai/plan", {"module": mod.name, "what": "lectures"}, page="ai")
    assert [(x["task"], x["model"]) for x in plan["targets"]] == [("notes", "haiku")] and {j["task"] for j in plan["jobs"]} == {"notes"}

    web.ctx.settings.llm["tasks"]["ask"] = {"provider": "cli", "command": ["no-such-program-xyz"]}
    rows = {r["task"]: r for r in next(i for i in req(web, "/api/connections")[1]["items"] if i["id"] == "model")["tasks"]}
    assert list(rows) == [None, "notes", "guide", "audio_script", "chat", "ask", "vision"]
    assert "was not found" in rows["ask"]["target"]["error"] and rows["chat"]["target"]["model"] == "local-1"
    assert rows["chat"]["provider"] == "cli" and rows["chat"]["local"] is True and shlex.split(rows["chat"]["command"])[-2:][0].endswith("fake_cli.py") and shlex.split(rows["chat"]["command"])[-1] == "{model}"
    assert rows["notes"]["provider"] == "" and rows[None]["provider"] == "claude_cli" and rows["guide"]["model"] == "sonnet"
    assert req(web, "/api/ai/ask", {"question": "q?", "rels": []}, page="ai")[0] == 400


def test_model_table_is_saved_and_checked_through_settings(web):
    s = web.ctx.settings
    s.config_path.write_text(json.dumps({"dest_root": str(s.dest_root), "llm": {"key_file": ".k", "stop_at": 0.7, "env": {"A": "1"}}}))
    st, g = req(web, "/api/settings", method="GET")
    table = {f["key"]: f for f in g["fields"] if f["table"]}
    assert {"llm.provider", "llm.model", "llm.tasks.chat.provider", "llm.tasks.audio_script.command", "llm.tasks.ask.local"} <= set(table)
    assert table["llm.tasks.chat.provider"]["options"][0] == ["", "Default"] and ["cli", "Any command"] in table["llm.provider"]["options"]
    assert not any(f["group"] == "AI" and f["key"] in ("llm.provider", "llm.model") for f in g["fields"])
    ok = {"llm.model": "sonnet", "llm.tasks.audio_script.provider": "openai_compat", "llm.tasks.audio_script.base_url": "http://localhost:11434/v1/",
          "llm.tasks.audio_script.model": "qwen3:14b", "llm.tasks.chat.provider": "cli", "llm.tasks.chat.command": 'opencode run -m "{model}" {prompt}',
          "llm.tasks.chat.model": "anthropic/claude-sonnet", "llm.tasks.chat.local": False}
    assert req(web, "/api/settings", {"changes": ok})[0] == 200
    raw = json.loads(s.config_path.read_text())["llm"]
    assert raw == {"key_file": ".k", "stop_at": 0.7, "env": {"A": "1"}, "model": "sonnet",
                   "tasks": {"audio_script": {"provider": "openai_compat", "base_url": "http://localhost:11434/v1", "model": "qwen3:14b"},
                             "chat": {"provider": "cli", "command": ["opencode", "run", "-m", "{model}", "{prompt}"], "model": "anthropic/claude-sonnet"}}}
    assert s.llm == raw
    for bad in ({"llm.tasks.ask.provider": "openai_compat"},
                {"llm.tasks.ask.provider": "cli"},
                {"llm.tasks.ask.base_url": "ftp://x"}, {"llm.tasks.ask.provider": "gpt"}, {"llm.tasks.ask.command": 'bad "quote'},
                {"llm.tasks.nope.provider": "cli"}):
        st, r = req(web, "/api/settings", {"changes": bad})
        assert st == 400, bad
    assert json.loads(s.config_path.read_text())["llm"] == raw

    back = {"llm.tasks.chat.provider": "", "llm.tasks.chat.command": "", "llm.tasks.chat.model": "",
            "llm.tasks.audio_script.provider": "", "llm.tasks.audio_script.base_url": "", "llm.tasks.audio_script.model": ""}
    assert req(web, "/api/settings", {"changes": back})[0] == 200
    assert json.loads(s.config_path.read_text())["llm"] == {"key_file": ".k", "stop_at": 0.7, "env": {"A": "1"}, "model": "sonnet"}


def test_notes_per_category_over_http(web, tmp_path):

    web.ctx.settings.llm = {"provider": "cli", "command": FAKE_CLI, "local": True, "env": {"FAKE_CLI_ANSWER": "# Notes\n\nbody"}}
    mod = next(d for d in web.ctx.root.iterdir() if d.is_dir())
    for wk in (1, 2):
        (mod / "Lectures" / f"Week {wk:02d}").mkdir(parents=True, exist_ok=True)
        (mod / "Lectures" / f"Week {wk:02d}" / f"{wk:02d} Topic.txt").write_text(f"topic {wk} " * 40)
    assert req(web, "/api/ai/state", {}, page="ai")[1]["group"] == "week"
    body = {"module": mod.name, "what": "lectures", "group": "term"}
    s, plan = req(web, "/api/ai/plan", body, page="ai")
    (job,) = plan["jobs"]
    assert (job["key"], job["kind"], job["task"], job["via"], job["note"]) == ("lecture_notes|term", "category_notes", "notes", "files", "from 2 files")
    assert job["out"] == "Notes/Lectures/Lectures - all weeks.md" and len(job["files"]) == 2
    assert req(web, "/api/ai/plan", {**body, "group": "year"}, page="ai")[0] == 400
    assert req(web, "/api/ai/notes", {**body, "group": "year"}, page="ai")[0] == 400
    assert [j["key"] for j in req(web, "/api/ai/plan", {**body, "group": "week"}, page="ai")[1]["jobs"]] == ["lecture_notes|week:1", "lecture_notes|week:2"]
    s, _ = req(web, "/api/ai/notes", {**body, "select": [{"module": mod.name, "key": "lecture_notes|term"}]}, page="ai")
    assert s == 200
    wait_job(web)
    assert (mod / "Notes" / "Lectures" / "Lectures - all weeks.md").exists() and not (mod / "Notes" / "Lectures" / "Week 01.md").exists()
    assert req(web, "/api/ai/plan", body, page="ai")[1]["runnable"] == 0

    assert req(web, "/api/settings", {"changes": {"notes.group": "year"}})[0] == 400
    assert req(web, "/api/settings", {"changes": {"notes.group": "term"}})[0] == 200
    assert req(web, "/api/ai/state", {}, page="ai")[1]["group"] == "term"
    assert req(web, "/api/ai/plan", {"module": mod.name, "what": "lectures", "force": True}, page="ai")[1]["jobs"][0]["kind"] == "category_notes"
    (mod / "Notes" / "Study guide.md").write_text("# guide")
    kinds = {n["name"]: n["kind"] for n in req(web, "/api/ai/generated", {})[1]["modules"][0]["notes"]}
    assert kinds == {"Lectures - all weeks.md": "note", "Study guide.md": "guide"}
    assert {p["name"] for p in req(web, "/api/ai/state", {}, page="ai")[1]["prompts"]} >= {"category_notes", "category_notes_merge"}


def test_study_quick_menu_backend_week_and_module_notes(web, tmp_path):

    mod = next(d for d in web.ctx.root.iterdir() if d.is_dir())
    (mod / "Lectures" / "Week 03").mkdir(parents=True)
    (mod / "Lectures" / "Week 03" / "Parsing.pdf").write_bytes(b"x")
    (mod / "Workshops").mkdir(exist_ok=True)
    (mod / "Workshops" / "w04Lab.txt").write_text("lab")
    (mod / "Notes" / "Lectures").mkdir(parents=True)
    (mod / "Notes" / "Lectures" / "Week 03.md").write_text("ALPHA notes of week 3")
    (mod / "Notes" / "Lectures" / "Week 03.md.bak").write_text("OLD")
    (mod / "Notes" / "own.md").write_text("BETA my own note")
    rel = lambda p: p.relative_to(web.ctx.root).as_posix()  # noqa: E731
    week = lambda p: req(web, "/api/ai/week?rel=" + __import__("urllib.parse").parse.quote(rel(p)), method="GET")[1]  # noqa: E731
    assert week(mod / "Lectures" / "Week 03" / "Parsing.pdf") == {"module": mod.name, "week": 3, "category": "lectures"}
    assert week(mod / "Workshops" / "w04Lab.txt") == {"module": mod.name, "week": 4, "category": "summaries"}
    assert week(mod / "Notes" / "Lectures" / "Week 03.md") == {"module": mod.name, "week": 3, "category": "lectures"}
    assert week(mod / "Notes" / "own.md") == {"module": mod.name, "week": None, "category": None}
    assert req(web, "/api/ai/week?rel=../x", method="GET")[0] == 400
    assert web.app.ai.module_notes(mod.name) == [rel(mod / "Notes" / "Lectures" / "Week 03.md"), rel(mod / "Notes" / "own.md")]
    body = json.dumps({"result": "ok", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 9, "output_tokens": 4}})
    fake = fake_command(tmp_path / "claude", out=body + "\n", stdin_to=tmp_path / "stdin.txt")
    web.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(fake)}
    s, r = req(web, "/api/ai/chat", {"messages": [{"role": "user", "text": "Summarise"}], "modules": [mod.name]}, page="study")
    sent = (tmp_path / "stdin.txt").read_text(encoding="utf-8")
    assert s == 200 and r["context"] == ["NOTE: Notes/Lectures/Week 03.md", "NOTE: Notes/own.md"] and "ALPHA" in sent and "BETA" in sent and "OLD" not in sent
    web.ctx.settings.notes["max_input_tokens"] = 5
    s, r = req(web, "/api/ai/chat", {"messages": [{"role": "user", "text": "Summarise"}], "modules": [mod.name]}, page="study")
    assert r["truncated"] is True and "BETA" not in (tmp_path / "stdin.txt").read_text(encoding="utf-8")
    assert req(web, "/api/ai/chat", {"messages": [{"role": "user", "text": "x"}], "modules": ["../.."]}, page="study")[0] == 400


def test_model_table_time_limit_thinking_and_answer_cap_round_trip(web):
    s = web.ctx.settings
    s.config_path.write_text(json.dumps({"dest_root": str(s.dest_root)}))
    on = {"llm.tasks.notes.provider": "openai_compat", "llm.tasks.notes.base_url": "http://localhost:1234/v1", "llm.tasks.notes.model": "qwen3",
          "llm.tasks.notes.timeout": 900, "llm.tasks.notes.thinking": "off", "llm.tasks.notes.cap_output": "on"}
    assert req(web, "/api/settings", {"changes": on})[0] == 200
    notes = json.loads(s.config_path.read_text())["llm"]["tasks"]["notes"]
    assert notes["timeout"] == 900 and notes["thinking"] is False and notes["cap_output"] is True
    row = next(r for r in web.app.model_rows() if r["task"] == "notes")
    assert (row["timeout"], row["thinking"], row["cap_output"]) == (900, "off", "on")
    assert req(web, "/api/settings", {"changes": {"llm.tasks.notes.timeout": 5}})[0] == 400
    assert req(web, "/api/settings", {"changes": {"llm.tasks.notes.timeout": "", "llm.tasks.notes.thinking": "", "llm.tasks.notes.cap_output": ""}})[0] == 200
    notes = json.loads(s.config_path.read_text())["llm"]["tasks"]["notes"]
    assert not {"timeout", "thinking", "cap_output"} & set(notes)


def test_files_group_by_setting_defaults_to_section_and_reaches_the_files_page(web):
    st, g = req(web, "/api/settings", method="GET")
    f = next(x for x in g["fields"] if x["key"] == "files.group_by")
    assert f["value"] == "section" and f["group"] == "Sync and files" and not f["restart"] and [o[0] for o in f["options"]] == ["section", "week"]
    assert req(web, "/api/alloc", method="GET")[1]["group_by"] == "section"
    assert req(web, "/api/settings", {"changes": {"files.group_by": "week"}})[0] == 200
    assert json.loads(web.ctx.settings.config_path.read_text())["files"] == {"group_by": "week"}
    assert req(web, "/api/alloc", method="GET")[1]["group_by"] == "week"
    assert req(web, "/api/settings", {"changes": {"files.group_by": "month"}})[0] == 400


def test_look_alike_deadlines_are_ticked_together_and_every_view_agrees_on_overdue(web, monkeypatch):
    web.mock.quizzes = [{"id": 81, "course": 7, "coursemodule": 501, "name": "Quiz Group A+B", "timeclose": NOW + DAY},
                        {"id": 82, "course": 7, "coursemodule": 502, "name": "Quiz Group A+B", "timeclose": NOW + DAY},
                        {"id": 83, "course": 7, "coursemodule": 503, "name": "Quiz W9", "timeclose": NOW + DAY + 60}]
    web.app.refresh()
    monkeypatch.setattr(web.ctx, "ts", lambda: NOW + 3 * DAY)

    def views():
        lst = {i["id"] for i in req(web, "/api/deadlines")[1]["items"] if i["overdue"]}
        cal = {i["id"] for i in req(web, f"/api/calendar?from={NOW - DAY}&to={NOW + 5 * DAY}")[1]["items"] if i["overdue"]}
        dig = {i["id"] for i in req(web, "/api/digest")[1]["overdue"]}
        assert lst == cal == dig and req(web, "/api/badges")[1]["overdue"] == len(lst)
        return lst
    assert views() == {"7:301:assign", "7:501:quiz_close", "7:502:quiz_close", "7:503:quiz_close"}
    assert req(web, "/api/deadline", {"id": "7:501:quiz_close", "done": True})[0] == 200
    assert views() == {"7:301:assign", "7:503:quiz_close"}
    assert req(web, "/api/deadline", {"id": "7:503:quiz_close", "hidden": True})[0] == 200
    assert views() == {"7:301:assign"}
    web.mock.quizzes.append({"id": 84, "course": 7, "coursemodule": 504, "name": "Quiz Group A+B", "timeclose": NOW + DAY})
    web.app.refresh()
    assert req(web, "/api/deadline", {"id": "7:301:assign", "done": True})[0] == 200
    assert views() == set() and req(web, "/api/badges")[1]["overdue"] == 0
    assert web.ctx.deadlines.get("7:504:quiz_close")["done"] == 1


def test_a_refused_post_still_reads_its_body_so_the_client_gets_the_403(web):
    import http.client
    payload = json.dumps({"pad": "x" * 200_000}).encode()
    for _ in range(5):
        c = http.client.HTTPConnection("127.0.0.1", web.port, timeout=10)
        c.request("POST", "/api/job/cancel", body=payload, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        assert r.status == 403 and json.loads(r.read())["error"] == "forbidden"
        c.close()


def test_extract_here_unpacks_a_zip_as_a_job_and_refuses_other_files(web):
    import zipfile
    (web.root / "Order").mkdir(exist_ok=True)
    with zipfile.ZipFile(web.root / "Order" / "Lab.zip", "w") as z:
        z.writestr("a.txt", "A")
    s, r = req(web, "/api/files/extract", {"rel": "Order/Lab.zip"})
    assert s == 200 and r["job"]
    j = wait_job(web)
    assert j["state"] == "done" and (web.root / "Order" / "Lab" / "a.txt").read_text() == "A"
    assert req(web, "/api/files/extract", {"rel": "Order/a.pdf"})[0] == 400


def test_a_new_study_folder_takes_effect_without_a_restart(web, tmp_path):
    other = tmp_path / "Elsewhere" / "Mod"
    other.mkdir(parents=True)
    (other / "n.md").write_text("new place")
    assert req(web, "/api/file?rel=Mod/n.md")[0] != 200
    s, r = req(web, "/api/settings", {"changes": {"dest_root": str(other.parent)}})
    assert s == 200 and r["restart"] == []
    s, r = req(web, "/api/file?rel=Mod/n.md")
    assert s == 200 and "new place" in str(r)
    assert req(web, "/api/tree")[1]["root"]["name"] == "Elsewhere"
