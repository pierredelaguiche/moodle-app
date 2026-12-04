
import json
import re
import time

import pytest
from playwright.sync_api import expect

pw = pytest.importorskip("playwright.sync_api")
from ui_seed import seed  # noqa: E402

MOD = "CSCI.999%20Test%20Module"


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip(f"Chromium not available: {e}")
        yield b
        b.close()


@pytest.fixture
def ui(browser, tmp_path):
    env = seed(tmp_path)
    ctx = browser.new_context(viewport={"width": 1360, "height": 860})
    ctx.add_init_script("try { localStorage.setItem('guide.seen', '1'); localStorage.setItem('setup.skip', %s) } catch (e) {}" % json.dumps(str(env.app.x.settings.home)))
    page = ctx.new_page()
    page.errors = []
    page.on("console", lambda m: page.errors.append((m.type, m.text)) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: page.errors.append(("pageerror", str(e))))
    page.set_default_timeout(8000)
    page.goto(env.url)
    page.wait_for_selector("#nav .navitem")
    env.page = page
    yield env
    ctx.close()
    env.srv.shutdown()
    env.srv.server_close()
    env.conn.close()
    env.mock.stop()


def goto(ui, route):
    ui.page.evaluate("(r) => { location.hash = r; }", "#/" + route)
    ui.page.wait_for_timeout(250)


LEAF = ".pane.left .frow.lf"


def expand_all(ui):

    goto(ui, "files")
    ui.page.wait_for_selector(".org .pane.left .frow")
    ui.page.locator("select.show").select_option("all")
    btn = ui.page.locator(".org:not(.organizing) .pane.left header button", has_text="Expand")
    for _ in range(6):
        if not ui.page.locator(".pane.left li.dir:not(.open)").count():
            break
        btn.click()
        ui.page.wait_for_timeout(120)
    ui.page.wait_for_selector(LEAF)


def sel_count(ui):
    return ui.page.locator(LEAF + ".selected").count()


def wait_job(ui):

    ui.page.wait_for_function("() => document.documentElement.dataset.busy === '0'", timeout=20000)
    ui.page.wait_for_timeout(300)



@pytest.mark.parametrize("route", ["", "files", "tracker", "calendar", "deadlines", "announcements", "history", "edit"])
def test_every_page_renders_without_console_or_csp_errors(ui, route):
    goto(ui, route)
    ui.page.wait_for_timeout(500)
    body = ui.page.inner_text("#main")
    assert "[object" not in body and "undefined" not in body and len(body) > 20
    assert ui.page.errors == []


def test_history_is_reachable_from_the_menu_and_not_from_announcements(ui):
    ui.page.click("#more")
    ui.page.get_by_role("menuitem", name="Activity", exact=True).click()
    ui.page.wait_for_selector("h1:has-text('Activity')")
    assert ui.page.locator(".hist").count() > 0
    goto(ui, "announcements")
    ui.page.wait_for_selector("h1:has-text('Announcements')")
    assert ui.page.get_by_role("button", name="Activity", exact=True).count() == 0
    assert not ui.page.locator("#nav >> text=History").count() and not ui.page.locator("#nav >> text=Activity").count()


def test_dashboard_digest_shows_focus_and_stats(ui):
    goto(ui, "")
    ui.page.wait_for_selector(".focus .f")
    txt = ui.page.inner_text("#main")
    assert "Do first" in txt and "Lab report" in txt and "Next 7 days" in txt and "Where you are in the term" in txt
    assert ui.page.locator(".stat").count() == 5



def test_click_ctrl_click_shift_click_and_keyboard_selection(ui):
    expand_all(ui)
    rows = ui.page.locator(LEAF)
    assert rows.count() == 10
    rows.nth(1).click()
    assert sel_count(ui) == 1
    rows.nth(4).click(modifiers=["Shift"])
    assert sel_count(ui) == 4
    rows.nth(7).click(modifiers=["ControlOrMeta"])
    assert sel_count(ui) == 5
    rows.nth(2).click(modifiers=["ControlOrMeta"])
    assert sel_count(ui) == 4
    assert ui.page.inner_text("#selbar .info") == "4 Moodle files selected"
    rows.nth(0).click()
    assert sel_count(ui) == 1
    ui.page.keyboard.press("Control+a")
    assert sel_count(ui) == 10
    ui.page.keyboard.press("Escape")
    assert sel_count(ui) == 0 and "on" not in (ui.page.get_attribute("#selbar", "class") or "")
    rows.nth(0).click()
    ui.page.keyboard.press("Shift+ArrowDown")
    ui.page.keyboard.press("Shift+ArrowDown")
    assert sel_count(ui) == 3


def test_rubber_band_selects_rows_under_the_box_and_adds_with_ctrl(ui):
    expand_all(ui)
    rows = ui.page.locator(LEAF)
    b0, b3 = rows.nth(0).bounding_box(), rows.nth(2).bounding_box()
    x = b0["x"] - 8
    ui.page.mouse.move(x, b0["y"] + 2)
    ui.page.mouse.down()
    ui.page.mouse.move(x + 90, b3["y"] + b3["height"] - 2, steps=8)
    ui.page.mouse.up()
    assert sel_count(ui) == 3
    assert ui.page.locator(".band").count() == 0
    b6 = rows.nth(6).bounding_box()
    ui.page.keyboard.down("Control")
    ui.page.mouse.move(x, b6["y"] + 2)
    ui.page.mouse.down()
    ui.page.mouse.move(x + 70, b6["y"] + b6["height"] - 2, steps=6)
    ui.page.mouse.up()
    ui.page.keyboard.up("Control")
    assert sel_count(ui) == 4



def test_download_selection_then_track_and_review(ui):
    expand_all(ui)
    ui.page.locator(".pane.right .frow.dir", has_text="Workshops").locator(".inc.direct").click()
    assert sel_count(ui) == 4
    ui.page.locator("#selbar").get_by_role("button", name="Download 4").click()
    wait_job(ui)
    assert len(list((ui.folder / "Workshops").glob("*.pdf"))) == 4
    ui.page.wait_for_selector(LEAF + ".st-downloaded")

    goto(ui, "files")
    ui.page.locator(".pane.right .frow.rf", has_text="Workshop").first.click()
    ui.page.keyboard.press("Shift+ArrowDown")
    ui.page.keyboard.press("r")
    ui.page.wait_for_selector(".rv")
    assert ui.page.locator(".rv").count() == 2
    goto(ui, "tracker")
    ui.page.wait_for_selector(".wk")
    assert ui.page.locator(".wk", has_text="W1").inner_text().split()[-1] == "1/3"
    totals = ui.page.inner_text(".course .ch")
    assert re.search(r"2/10", totals)


def test_ignore_has_undo_and_context_menu_works(ui):
    expand_all(ui)
    row = ui.page.locator(LEAF, has_text="Lecture 1.0")
    row.click(button="right")
    ui.page.get_by_role("menuitem", name=re.compile("^Ignore")).click()
    ui.page.wait_for_selector(".toast >> text=Ignored 1")
    ui.page.wait_for_selector(".frow.st-ignored")
    assert ui.page.locator(".frow.st-ignored").count() == 1
    ui.page.locator(".toast button", has_text="Undo").click()
    wait_job(ui)
    ui.page.wait_for_function("() => !document.querySelector('.frow.st-ignored')")


def test_tracker_week_button_marks_whole_week_done(ui):
    ids = [k for k, p in ui.ctx.pending.items() if p.item.section_no == 3]
    ui.app.download(ids)
    for _ in range(50):
        if not (ui.app.job and ui.app.job.running):
            break
        time.sleep(0.1)
    goto(ui, "tracker")
    ui.page.locator(".wk", has_text="W3").click()
    ui.page.get_by_role("button", name="Mark whole week reviewed").click()
    ui.page.wait_for_selector(".wk.done")
    assert "W3" in ui.page.locator(".wk.done").inner_text()



def test_deadline_done_button_and_touch_swipe(ui):
    goto(ui, "deadlines")
    ui.page.wait_for_selector(".item")
    item = ui.page.locator(".item", has_text="Coursework 1")
    assert item.locator("input[type=checkbox]").count() == 0 and item.locator(".selbox").count() == 1
    item.get_by_role("button", name="Mark done").click()
    ui.page.wait_for_function("() => ![...document.querySelectorAll('.item')].some(e => e.textContent.includes('Coursework 1'))")
    assert ui.ctx.deadlines.get("7:301:assign")["done"] == 1
    ui.page.locator("label:has-text('Show done') input").check()
    ui.page.wait_for_selector(".item.done")
    ui.page.locator(".item", has_text="Project plan").evaluate("""(el) => {
      const r = el.getBoundingClientRect(), y = r.top + r.height / 2;
      const ev = (t, x) => el.dispatchEvent(new PointerEvent(t, { pointerType: 'touch', pointerId: 7, clientX: x, clientY: y, bubbles: true }));
      ev('pointerdown', r.left + 40); ev('pointermove', r.left + 120); ev('pointermove', r.left + 220); ev('pointerup', r.left + 220); }""")
    ui.page.wait_for_function("() => [...document.querySelectorAll('.item')].some(e => e.textContent.includes('Project plan') && e.classList.contains('done'))")
    assert ui.ctx.deadlines.get("7:303:assign")["done"] == 1
    ui.page.locator(".toast button", has_text="Undo").last.click()
    ui.page.wait_for_function("() => ![...document.querySelectorAll('.item')].some(e => e.textContent.includes('Project plan') && e.classList.contains('done'))")


def test_deadlines_shift_range_and_bulk_hide(ui):
    goto(ui, "deadlines")
    ui.page.wait_for_selector(".item")
    items = ui.page.locator(".list .item")
    items.nth(0).click()
    items.nth(2).click(modifiers=["Shift"])
    assert ui.page.locator(".item.selected").count() == 3
    ui.page.get_by_role("button", name="Hide").click()
    ui.page.wait_for_function("() => document.querySelectorAll('.item.selected').length === 0")
    assert len(ui.ctx.deadlines.all_for_ics()) == 7



def test_announcement_expands_and_marks_read_and_html_is_plain_text(ui):
    goto(ui, "announcements")
    ui.page.get_by_role("button", name="Notice 0").click()
    ui.page.wait_for_selector(".msg")
    assert "Hello" in ui.page.inner_text(".msg") and "<" not in ui.page.inner_text(".msg") and "alert" not in ui.page.inner_text(".msg")
    assert ui.ctx.announcements.recent(5, unread_only=True).__len__() == 2
    assert ui.page.errors == []



def test_calendar_add_edit_drag_and_delete_own_event(ui):
    goto(ui, "calendar")
    ui.page.get_by_role("button", name="Agenda").click()
    ui.page.get_by_role("button", name="Week").click()
    ui.page.get_by_role("button", name="Month").click()
    ui.page.get_by_role("button", name="Add event").click()
    dlg = ui.page.locator("dialog")
    dlg.get_by_label("Title").fill("Study block")
    today = ui.page.evaluate("() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }")
    dlg.get_by_label("Starts").fill(f"{today}T10:00")
    dlg.get_by_label("Ends (optional)").fill(f"{today}T11:00")
    dlg.get_by_role("button", name="Add", exact=True).click()
    ui.page.wait_for_selector(".ev.own")
    assert ui.page.locator(".ev.own").inner_text().endswith("Study block")
    assert len(ui.ctx.events.all()) == 1

    chip = ui.page.locator(".ev.own")
    today_cell = ui.page.locator(".day.today")
    target = ui.page.locator(".day:not(.today):not(.out)").first
    before = ui.ctx.events.all()[0]["start_ts"]
    chip.drag_to(target)
    ui.page.wait_for_function("() => document.querySelector('.toast')")
    after = ui.ctx.events.all()[0]["start_ts"]
    assert after != before and (after - before) % 86400 == 0

    ui.page.locator(".ev.own").click()
    ui.page.locator(".side").get_by_role("button", name="Delete").click()
    ui.page.locator("dialog").get_by_role("button", name="Delete").click()
    ui.page.wait_for_function("() => !document.querySelector('.ev.own')")
    assert ui.ctx.events.all() == []


def test_calendar_keyboard_navigation_and_week_view(ui):
    goto(ui, "calendar")
    title0 = ui.page.inner_text(".phead .sub")
    ui.page.keyboard.press("ArrowRight")
    ui.page.wait_for_function("(t) => document.querySelector('.phead .sub').textContent !== t", arg=title0)
    ui.page.keyboard.press("t")
    ui.page.wait_for_function("(t) => document.querySelector('.phead .sub').textContent === t", arg=title0)
    ui.page.keyboard.press("w")
    ui.page.wait_for_selector(".tgrid")
    assert ui.page.locator(".tcol").count() == 7



def test_editor_saves_with_ctrl_s_and_keeps_indentation_and_lists(ui):
    p = ui.folder / "Notes" / "todo.txt"
    goto(ui, "edit/" + __import__("urllib.parse").parse.quote(f"CSCI.999 Test Module/Notes/todo.txt", safe=""))
    ta = ui.page.locator(".edbody textarea")
    ta.wait_for()
    ta.click()
    ui.page.keyboard.press("Control+End")
    ui.page.keyboard.type("three")
    assert "Unsaved" in ui.page.inner_text(".edbar")
    ui.page.keyboard.press("Control+s")
    ui.page.wait_for_function("() => document.querySelector('.edbar').textContent.includes('Saved')")
    assert p.read_text() == "one\ntwo\nthree"
    assert list((ui.home / "backups").rglob("*todo.txt"))


def test_editor_markdown_list_continuation_and_tab(ui):
    goto(ui, "edit/" + __import__("urllib.parse").parse.quote("CSCI.999 Test Module/Notes/week1.md", safe=""))
    ta = ui.page.locator(".edbody textarea")
    ta.wait_for()
    ta.click()
    ui.page.keyboard.press("Control+End")
    ui.page.keyboard.type("\n- first")
    ui.page.keyboard.press("Enter")
    ui.page.keyboard.type("second")
    assert ta.input_value().endswith("- first\n- second")
    ui.page.keyboard.press("Tab")
    assert ta.input_value().endswith("- second    ")
    ui.page.wait_for_selector(".md li:has-text('second')")


def test_editor_conflict_dialog_offers_overwrite(ui):
    p = ui.folder / "Notes" / "todo.txt"
    goto(ui, "edit/" + __import__("urllib.parse").parse.quote("CSCI.999 Test Module/Notes/todo.txt", safe=""))
    ta = ui.page.locator(".edbody textarea")
    ta.wait_for()
    ta.click()
    ui.page.keyboard.type("mine ")
    p.write_text("changed elsewhere\n")
    ui.page.keyboard.press("Control+s")
    ui.page.wait_for_selector("dialog >> text=changed on disk")
    ui.page.locator("dialog").get_by_role("button", name="Keep editing").click()
    assert p.read_text() == "changed elsewhere\n"
    ui.page.keyboard.press("Control+s")
    ui.page.locator("dialog").get_by_role("button", name="Overwrite").click()
    ui.page.wait_for_function("() => document.querySelector('.edbar').textContent.includes('Saved')")
    assert p.read_text() == "one\ntwo\nmine "


def test_study_new_file_and_pdf_beside_it_in_tiles(ui):
    goto(ui, "edit")
    ui.page.get_by_role("button", name="Create a new file").click()
    dlg = ui.page.locator("dialog.creator")
    dlg.get_by_label("Name").fill("fresh")
    dlg.get_by_role("button", name="Create").click()
    ui.page.wait_for_selector(".edtab >> text=fresh.md")
    assert (ui.folder / "Notes" / "fresh.md").read_text() == "# fresh\n\n"
    row = ui.page.locator(".st-file", has_text="sheet.pdf")
    row.hover()
    row.locator(".st-own").click()
    ui.page.wait_for_selector(".edbody iframe")
    assert ui.page.locator(".edtab").count() == 2 and ui.page.locator(".st-tiles").get_attribute("data-n") == "2"
    ui.page.locator(".edtab", has_text="sheet.pdf").locator(".x").click()
    ui.page.wait_for_function("() => document.querySelectorAll('.edtab').length === 1")


def test_unsaved_tab_asks_before_closing(ui):
    goto(ui, "edit/" + __import__("urllib.parse").parse.quote("CSCI.999 Test Module/Notes/todo.txt", safe=""))
    ta = ui.page.locator(".edbody textarea")
    ta.wait_for()
    ta.click()
    ui.page.keyboard.type("x")
    ui.page.locator(".edtab .x").click()
    ui.page.locator("dialog").get_by_role("button", name="Cancel").click()
    assert ui.page.locator(".edtab").count() == 1
    assert (ui.folder / "Notes" / "todo.txt").read_text() == "one\ntwo\n"



def test_command_palette_jumps_to_a_file_and_a_page(ui):
    goto(ui, "files")
    ui.page.keyboard.press("Escape")
    ui.page.keyboard.press("Control+k")
    ui.page.locator("#palette input").fill("week1")
    ui.page.keyboard.press("Enter")
    ui.page.wait_for_selector(".edtab >> text=week1.md")
    ui.page.keyboard.press("Control+k")
    ui.page.locator("#palette input").fill("track")
    ui.page.keyboard.press("Enter")
    ui.page.wait_for_selector("h1:has-text('Tracker')")


def test_go_shortcuts_and_help_dialog(ui):
    goto(ui, "")
    ui.page.keyboard.press("g")
    ui.page.keyboard.press("c")
    ui.page.wait_for_selector("h1:has-text('Calendar')")
    ui.page.keyboard.press("?")
    ui.page.wait_for_selector("h2:has-text('Keyboard and mouse')")
    assert "help/keys" in ui.page.url


def test_sidebar_collapses_and_theme_toggles(ui):
    ui.page.keyboard.press("[")
    assert "collapsed" in ui.page.get_attribute("#app", "class")
    ui.page.keyboard.press("[")
    assert "collapsed" not in ui.page.get_attribute("#app", "class")
    goto(ui, "settings/appearance")
    ui.page.get_by_label("Theme").select_option("dark")
    assert ui.page.evaluate("document.documentElement.dataset.theme") == "dark"
    ui.page.get_by_label("Theme").select_option("system")
    assert ui.page.evaluate("document.documentElement.dataset.theme") is None
    ui.page.get_by_role("radio", name="Green").click()
    ui.page.get_by_label("Text size").select_option("large")
    assert ui.page.evaluate("[document.documentElement.dataset.accent, getComputedStyle(document.documentElement).getPropertyValue('--fs').trim()]") == ["green", "16px"]
    ui.page.get_by_label("Start page").select_option("tracker")
    ui.page.goto(ui.url.split("#")[0])
    ui.page.wait_for_selector("#nav .navitem[aria-current=page][data-nav=tracker]")
    assert ui.page.evaluate("document.documentElement.dataset.accent") == "green"
    goto(ui, "settings/App")
    ui.page.get_by_label("Start page").select_option("")
    ui.page.get_by_role("radio", name="Blue").click()
    ui.page.get_by_label("Text size").select_option("normal")
    assert ui.page.evaluate("[document.documentElement.dataset.accent, document.documentElement.dataset.size, localStorage.getItem('ui.start')]") == [None, None, None]
    assert ui.page.locator(".set-copy code").first.inner_text().endswith("config.json")


def test_colours_tint_and_gradient_drive_the_theme_and_reset(ui):
    goto(ui, "settings/appearance")
    css = "(k) => getComputedStyle(document.documentElement).getPropertyValue(k).trim()"
    bg = ui.page.evaluate(f"({css})('--bg')")
    ui.page.get_by_label("Custom colour").fill("#c0335e")
    assert ui.page.evaluate("[document.documentElement.dataset.accent, localStorage.getItem('ui.accent')]") == ["custom", "#c0335e"]
    assert ui.page.get_by_role("radio", name="Blue").get_attribute("aria-checked") == "false"
    ui.page.get_by_label("Tint").fill("60")
    assert ui.page.evaluate(f"({css})('--tint')") == "7.20%"
    assert ui.page.evaluate(f"({css})('--bg')") != bg
    ui.page.get_by_label("Gradient colour").fill("#0d7a80")
    assert ui.page.get_by_role("checkbox", name="Gradient").is_checked()
    ui.page.reload()
    ui.page.wait_for_selector(".swatches")
    assert ui.page.evaluate("[document.documentElement.dataset.accent, document.documentElement.dataset.wash, localStorage.getItem('ui.tint')]") == ["custom", "on", "60"]
    assert ui.page.evaluate("getComputedStyle(document.body).backgroundImage").startswith("radial-gradient")
    ui.page.get_by_role("button", name="Reset colours").click()
    assert ui.page.evaluate("[document.documentElement.dataset.accent, document.documentElement.dataset.wash, document.documentElement.getAttribute('style'), localStorage.getItem('ui.accent'), localStorage.getItem('ui.tint'), localStorage.getItem('ui.wash')]") == [None, None, "", None, None, None]
    assert ui.page.evaluate(f"({css})('--bg')") == bg


def test_check_moodle_button_runs_a_job_and_updates_badges(ui):
    ui.mock.discussions[61].append({"discussion": 6000, "subject": "Late news", "message": "<p>x</p>", "created": int(time.time()), "modified": int(time.time())})
    ui.page.get_by_role("button", name="Check Moodle").click()
    wait_job(ui)
    ui.page.wait_for_function("() => document.querySelector('#pill-announcements').textContent === '4'")


def test_phone_width_menu_drawer(ui):
    ui.page.set_viewport_size({"width": 390, "height": 800})
    ui.page.wait_for_timeout(200)
    assert ui.page.locator("#menubtn").is_visible()
    ui.page.click("#menubtn")
    assert "menuopen" in ui.page.get_attribute("#app", "class")
    ui.page.locator("#nav a", has_text="Calendar").click()
    ui.page.wait_for_selector("h1:has-text('Calendar')")
    assert "menuopen" not in ui.page.get_attribute("#app", "class")
    assert ui.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


def test_markdown_preview_typesets_maths(ui):
    md = ui.folder / "Notes" / "maths.md"
    md.write_text("Derivation of `$abbbbc$`: $`$S \\Rightarrow aB \\Rightarrow abbbbc$`$\n\nPlain $x^2$ and a price of $5 or $6 stay.\n\n$$\n\\sum_{i=1}^n i = \\frac{n(n+1)}{2}\n$$\n\n```math\nE = mc^2\n```\n\n`$notmath` stays code and `a $ b` too.\n")
    goto(ui, "edit/" + __import__("urllib.parse").parse.quote("CSCI.999 Test Module/Notes/maths.md", safe=""))
    ui.page.wait_for_selector(".md .katex")
    prev = ui.page.locator(".md")
    assert prev.locator(".katex").count() == 5 and prev.locator(".math-block").count() == 2
    text = prev.inner_text()
    assert "$5 or $6" in text and "$notmath" in text and "$`" not in text
    assert prev.locator(".katex-error, .math-raw").count() == 0
    ui.page.wait_for_function("() => [...document.fonts].some(f => f.family.includes('KaTeX') && f.status === 'loaded')", timeout=5000)


def test_help_page_quick_start_and_sidebar_button(ui):
    ui.page.click("#helpbtn")
    ui.page.wait_for_selector("h2:has-text('Quick start')")
    assert ui.page.locator(".gd-check li").count() == 4
    assert ui.page.locator(".gd-check li.ok").count() >= 2
    for title in ("Files", "AI notes", "Keyboard and mouse"):
        assert ui.page.get_by_role("heading", name=title, exact=True).count() == 1
    ui.page.click("#more")
    names = ui.page.get_by_role("menuitem").all_inner_texts()
    assert not any("Dark" in n for n in names)


def test_signed_out_shows_sign_in_again_in_the_sidebar_and_settings(ui):
    ui.app.signed_out, ui.app.scan_error = True, "core_webservice_get_site_info: invalidtoken - Invalid token"
    ui.page.reload()
    ui.page.wait_for_selector("#signin")
    assert "signed you out" in ui.page.locator("#syncwhen").inner_text()
    goto(ui, "settings/Setup")
    card = ui.page.locator(".conn[data-id=moodle]")
    card.get_by_role("button", name="Sign in again…").wait_for()
    assert "Signed out" in card.inner_text()
    ui.app.signed_out, ui.app.scan_error = False, None


def test_setup_wizard_walks_through_university_sign_in_folder_and_done(ui):
    goto(ui, "welcome/uni")
    body = ui.page.locator(".ob-body")
    assert ui.page.locator("#ob-unis option[value='Lancaster University']").count() == 1
    assert ui.page.get_by_label("University or Moodle address").input_value() == ui.mock.base
    assert body.get_by_role("button", name="Continue").count() == 1
    goto(ui, "welcome/signin")
    signin = ui.page.locator(".ob-body[data-step=signin]")
    if signin.count():
        assert signin.locator(".ob-paste textarea").count() == 1
    goto(ui, "welcome/folder")
    ui.page.wait_for_selector(".ob-body")
    goto(ui, "welcome/done")
    ui.page.wait_for_selector(".ob-body[data-step=done]")
    assert ui.page.locator(".ob-steps li.ok").count() >= 2
    ui.page.get_by_role("button", name="Check Moodle and see my files").click()
    ui.page.wait_for_url("**#/files*")


def test_first_visit_opens_the_quick_start_when_setup_is_incomplete(ui):
    ui.app.x.settings.dest_root = None
    fresh = ui.page.context.browser.new_context(viewport={"width": 1200, "height": 800})
    page = fresh.new_page()
    page.goto(ui.url)
    page.wait_for_selector(".ob-body[data-step=signin]")
    assert "#/welcome" in page.url
    page.goto(ui.url + "#/files")
    page.wait_for_selector("#nav .navitem")
    page.reload()
    page.wait_for_selector("#nav .navitem")
    assert "#/welcome" not in page.url
    page.goto(ui.url.split("#")[0])
    page.wait_for_selector(".ob-body[data-step=signin]")
    page.get_by_role("link", name="Skip for now").click()
    page.goto(ui.url.split("#")[0] + "&again=1")
    page.wait_for_selector("#nav .navitem")
    page.wait_for_timeout(400)
    assert "#/welcome" not in page.url
    fresh.close()


def test_overdue_deadline_ticked_done_leaves_the_list(ui):
    page = ui.page
    goto(ui, "deadlines")
    row = page.locator(".item", has_text="Lab report")
    row.wait_for()
    assert "Overdue" in row.inner_text()
    pill = page.locator("#pill-deadlines")
    assert pill.inner_text() == "1" and "hot" in pill.get_attribute("class") and pill.get_attribute("title") == "1 overdue"
    row.locator(".donebtn").click()
    page.wait_for_function("() => ![...document.querySelectorAll('.item')].some((e) => e.textContent.includes('Lab report'))")
    page.wait_for_function("() => { const p = document.querySelector('#pill-deadlines'); return p.hidden || !p.classList.contains('hot'); }")
    assert pill.is_hidden() or "overdue" not in (pill.get_attribute("title") or "")
    page.get_by_label("Show done, hidden and older").check()
    row = page.locator(".item", has_text="Lab report")
    assert "done" in row.get_attribute("class") and "Overdue" not in row.inner_text()
    goto(ui, "calendar")
    page.locator(".done", has_text="Lab report").first.wait_for()
    assert page.locator(".overdue").count() == 0


def test_organize_mode_plans_moodle_and_own_files_applies_and_undoes(ui):
    from studyhall.services.files import FileService
    FileService(ui.ctx).download([e for e in ui.ctx.pending.values() if e.item.section_no == 1])
    before = {r.key: r.rel_path for r in ui.ctx.files.all() if r.status == "downloaded"}
    assert before and all("/Week" not in p for p in before.values())
    module = next(c for c in ui.ctx.courses.tracked() if c["folder_rel"])["folder_rel"]
    own = ui.ctx.root / module / "misc" / "week2 reading notes.txt"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text("mine")
    page = ui.page
    goto(ui, "settings/Organization")
    page.wait_for_selector("text=Per-course organization")
    page.get_by_label("Course layout", exact=True).select_option("week_category")
    assert page.get_by_role("button", name="Organize this course in Files").is_disabled()
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_selector(".toast >> text=Saved")
    page.locator(".set-save").wait_for(state="hidden")
    assert set(before.values()) == {r.rel_path for r in ui.ctx.files.all() if r.status == "downloaded"}
    page.get_by_role("button", name="Organize this course in Files").click()
    page.wait_for_selector(".org.organizing > .pane.plan")
    assert page.get_by_role("button", name="Organize", exact=True).get_attribute("aria-pressed") == "true"
    assert page.evaluate("document.querySelector('.pane.left').inert") is True
    page.locator("#oplan").click()
    page.wait_for_selector(".pane.plan .otree")
    dirs = page.locator(".otree .frow.dir .name").all_inner_texts()
    assert "Week 01" in dirs and "Week 02" in dirs
    assert page.locator('.otree .frow[data-now$="week2 reading notes.txt"] .otag.k-own').count() == 1
    page.wait_for_function("document.querySelectorAll('.oarrows .ar').length > 0")
    page.get_by_role("button", name="Apply").click()
    page.wait_for_selector(".toast >> text=Organized")
    after = {r.key: r.rel_path for r in ui.ctx.files.all() if r.key in before}
    assert all("/Week 01/" in p and (ui.ctx.root / p).is_file() for p in after.values())
    moved = list((ui.ctx.root / module / "Week 02").rglob("week2 reading notes.txt"))
    assert len(moved) == 1 and moved[0].read_text() == "mine" and not own.parent.exists()
    page.get_by_role("button", name="Undo last organize").click()
    page.wait_for_selector(".toast >> text=Organize undone")
    assert {r.key: r.rel_path for r in ui.ctx.files.all() if r.key in before} == before
    assert all((ui.ctx.root / p).is_file() for p in before.values()) and own.read_text() == "mine"
    page.get_by_role("button", name="Download", exact=True).click()
    page.wait_for_selector(".org:not(.organizing)")
    assert page.evaluate("document.querySelector('.pane.plan').inert") is True
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


def test_organize_mode_applies_name_styles_and_lets_you_edit_a_path(ui):
    from studyhall.services.files import FileService
    FileService(ui.ctx).download([e for e in ui.ctx.pending.values() if e.item.section_no == 1])
    before = {r.key: r.rel_path for r in ui.ctx.files.all() if r.status == "downloaded"}
    page = ui.page
    goto(ui, "settings/Organization")
    page.get_by_label("Folder name style").select_option("snake")
    page.get_by_label("File name style").select_option("kebab")
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_selector(".toast >> text=Saved")
    goto(ui, "files")
    page.get_by_role("button", name="Organize", exact=True).click()
    page.get_by_role("button", name="Plan all modules").click()
    page.wait_for_selector(".pane.plan .otree")
    names = page.locator(".otree .frow.rf.mv .name").all_inner_texts()
    assert len(names) == len(before) and all(n == n.lower() and " " not in n for n in names)
    first = page.locator(".otree .frow.rf.mv").first
    first.hover()
    first.get_by_role("button", name="Edit path of").click()
    page.locator(".pane.plan .opath").fill("Picked/renamed-by-me.pdf")
    page.locator(".pane.plan .opath").press("Enter")
    assert "Picked" in page.locator(".otree .frow.dir .name").all_inner_texts()
    page.get_by_role("button", name="Apply").click()
    page.wait_for_selector(".toast >> text=Organized")
    after = {r.key: r.rel_path for r in ui.ctx.files.all() if r.key in before}
    assert any(p.endswith("/Picked/renamed-by-me.pdf") for p in after.values())
    assert all(" " not in p.split("/", 1)[1] for p in after.values())
    page.get_by_role("button", name="Undo last organize").click()
    page.wait_for_selector(".toast >> text=Organize undone")
    assert {r.key: r.rel_path for r in ui.ctx.files.all() if r.key in before} == before
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


def test_organize_plans_only_the_selection_and_shares_the_splitter(ui):
    from studyhall.services.files import FileService
    module = next(c for c in ui.ctx.courses.tracked() if c["folder_rel"])["folder_rel"]
    for d in ("loose", "other"):
        (ui.ctx.root / module / d).mkdir(parents=True, exist_ok=True)
        (ui.ctx.root / module / d / f"week3 {d}.txt").write_text(d)
    FileService(ui.ctx).download([e for e in ui.ctx.pending.values() if e.item.section_no == 1][:1])
    page = ui.page
    goto(ui, "files")
    page.get_by_role("button", name="Organize", exact=True).click()
    page.wait_for_selector(".org.organizing > .pane.plan")
    page.locator(".org .splitter.s2").focus()
    page.keyboard.press("ArrowLeft")
    split = page.evaluate("localStorage.getItem('fsplit')")
    assert split and abs(float(split) - 0.45) < 0.01
    widths = page.evaluate("[...document.querySelectorAll('.org > .pane.right, .org > .pane.plan')].map((e) => e.getBoundingClientRect().width)")
    assert widths[0] < widths[1]
    page.locator(f'.pane.right .frow[data-sel="p:{module}/loose"] .name').click()
    page.get_by_role("button", name="Plan selected (1)").click()
    page.wait_for_selector(".pane.plan .otree")
    moved = page.locator(".otree .frow.rf.mv").evaluate_all("(rs) => rs.map((r) => r.dataset.now)")
    assert moved == [f"{module}/loose/week3 loose.txt"]
    page.wait_for_function("document.querySelectorAll('.oarrows .ar').length > 0")
    page.get_by_role("button", name="Discard plan").click()
    page.get_by_role("button", name="Download", exact=True).click()
    page.wait_for_selector(".org:not(.organizing)")
    page.wait_for_timeout(700)
    lw = page.evaluate("[...document.querySelectorAll('.org > .pane.left, .org > .pane.right')].map((e) => e.getBoundingClientRect().width)")
    assert lw[0] < lw[1]
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


def test_organize_plan_can_be_changed_with_the_menu_and_by_dragging(ui):
    module = next(c for c in ui.ctx.courses.tracked() if c["folder_rel"])["folder_rel"]
    for d in ("loose", "other"):
        (ui.ctx.root / module / d).mkdir(parents=True, exist_ok=True)
        (ui.ctx.root / module / d / f"week3 {d}.txt").write_text(d)
    (ui.ctx.root / module / "other" / "keep me.txt").write_text("k")
    page = ui.page
    goto(ui, "files")
    page.get_by_role("button", name="Organize", exact=True).click()
    page.get_by_role("button", name="Plan all modules").click()
    page.wait_for_selector(".pane.plan .otree")
    row = page.locator(f'.otree .frow.rf[data-now="{module}/loose/week3 loose.txt"]')
    row.click(button="right")
    page.get_by_role("menuitem", name="Change destination…").click()
    dlg = page.locator("dialog.picker")
    dlg.locator(f'li[data-dir="{module}/other"]').click()
    dlg.get_by_role("button", name="Use this folder").click()
    expect(row).to_have_attribute("data-to", f"{module}/other/week3 loose.txt")
    expect(row.locator(".otag")).to_have_text("Your choice")
    keep = page.locator(f'.otree .frow.rf[data-now="{module}/other/keep me.txt"]')
    keep.drag_to(page.locator(f'.otree .frow.dir[data-to="{module}"]'))
    expect(keep).to_have_attribute("data-to", f"{module}/keep me.txt")
    row.click(button="right")
    page.get_by_role("menuitem", name="Back to the plan").click()
    expect(row).not_to_have_attribute("data-to", f"{module}/other/week3 loose.txt")
    row.click(button="right")
    page.get_by_role("menuitem", name="Keep where it is").click()
    page.locator("#oapply").click()
    page.wait_for_selector(".toast >> text=Organized")
    assert (ui.ctx.root / module / "keep me.txt").read_text() == "k"
    assert (ui.ctx.root / module / "loose" / "week3 loose.txt").read_text() == "loose"
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


def test_settings_lists_show_their_values_and_one_bar_saves_every_section(ui):
    page = ui.page
    goto(ui, "settings/Sync and files")
    page.locator(".set-adv summary", has_text="Advanced").last.click()
    assert page.get_by_label("Categories with week subfolders").input_value() == "Workshops\nLectures"
    page.get_by_label("Downloads at the same time").fill("2")
    page.locator('.set-nav .navitem[data-k="Setup"]').click()
    page.get_by_role("button", name="Gentle on Moodle").click()
    assert "Wait between checks (minutes)" in page.locator(".set-diff").inner_text()
    page.get_by_role("button", name="Add to unsaved changes").click()
    assert "2 unsaved changes" in page.locator(".set-save").inner_text()
    page.get_by_role("button", name="Save changes").click()
    page.wait_for_selector(".toast >> text=Saved")
    raw = json.loads(ui.ctx.settings.config_path.read_text())
    assert raw["sync"]["parallel_downloads"] == 1 and raw["sync"]["min_interval_minutes"] == 60
    page.locator(".set-search-input").fill("zzz-nothing")
    assert page.locator(".set-none").inner_text() == "No setting matches “zzz-nothing”."
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


@pytest.mark.skipif(__import__("os").name == "nt", reason="fake installers are shell scripts")
def test_add_ons_install_and_remove_the_kokoro_voice(ui, tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "unit"))
    from test_addons import FAKE_KOKORO, UV
    (tmp_path / "uv.sh").write_text(UV)
    monkeypatch.setenv("PYTHONPATH", str(FAKE_KOKORO))
    monkeypatch.setenv("REAL_PY", sys.executable)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    ui.app.x.settings.addons = {"uv_installer": (tmp_path / "uv.sh").as_uri(), "local_servers": [["Ollama", "http://127.0.0.1:9/v1"], ["llama.cpp", "http://127.0.0.1:8/v1"]]}
    goto(ui, "settings/Add-ons")
    card = ui.page.locator("[data-addon=kokoro]")
    expect(card).to_contain_text("Not installed")
    local = ui.page.locator("[data-addon=local]")
    assert local.count() == 1 and local.locator(".la-row").count() == 2
    assert local.locator("[data-platform='llama.cpp']").count() == 1
    card.get_by_role("button", name="Install…").click()
    ui.page.get_by_role("button", name="Install", exact=True).click()
    expect(card).to_contain_text("Installed", timeout=20000)
    card.get_by_role("button", name="Start").click()
    expect(card).to_contain_text("Running")
    card.get_by_role("button", name="Remove…").click()
    ui.page.get_by_role("button", name="Remove", exact=True).click()
    expect(card).to_contain_text("Not installed")
    ui.app.addons.stop_voice()


def test_a_stopped_app_closes_its_tab_or_says_it_stopped(ui):
    with ui.page.context.expect_page() as opened:
        ui.page.evaluate("u => window.open(u)", ui.url)
    page = opened.value
    page.wait_for_selector("#nav .navitem")
    assert page.evaluate("history.length") == 1
    page.evaluate("stopped()")
    page.wait_for_event("close", timeout=5000)
    assert page.is_closed()
    goto(ui, "files")
    goto(ui, "settings")
    ui.page.evaluate("history.pushState(null, '', location.href); stopped()")
    ui.page.wait_for_selector(".stopped h2:has-text('Studyhall has stopped')")
