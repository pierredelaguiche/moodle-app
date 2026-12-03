
import json
from urllib.parse import quote

import pytest

pw = pytest.importorskip("playwright.sync_api")
from test_ui import browser, goto, ui  # noqa: E402,F401  (fixtures/helpers)

MOD = "CSCI.999 Test Module"


def open_file(ui, name):
    goto(ui, "edit/" + quote(f"{MOD}/Notes/{name}", safe=""))
    ui.page.wait_for_selector(f".edtab >> text={name}")


def fake_model(ui, tmp_path, answer):
    out, fake = tmp_path / "o.json", tmp_path / "claude"
    out.write_text(json.dumps({"result": answer, "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 30, "output_tokens": 9}}))
    fake.write_text(f"#!/bin/sh\ncat > {tmp_path}/stdin.txt\ncat {out}\n")
    fake.chmod(0o755)
    ui.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(fake)}
    return tmp_path / "stdin.txt"


def send(page):

    page.locator(".st-ask").get_by_role("button", name="Send").click()
    page.wait_for_selector("dialog[open] >> text=Send to haiku?")
    assert "Your text is sent to Anthropic." in page.locator("dialog[open]").inner_text()
    page.locator("dialog[open]").get_by_role("button", name="Send").click()


def clean(ui):
    ui.page.wait_for_timeout(300)
    assert [e for e in ui.page.errors if e[0] in ("pageerror", "error")] == [], ui.page.errors


def test_study_replaces_the_editor_in_the_menu_and_lists_the_module_files(ui):
    names = ui.page.locator("#nav .navitem[data-nav]").all_inner_texts()
    assert any(n.startswith("Study") for n in names) and not any(n.startswith("Editor") for n in names)
    goto(ui, "study")
    ui.page.wait_for_selector(".st-file")
    assert ui.page.locator(".st-side").get_by_label("Module", exact=True).input_value() == MOD
    assert sorted(ui.page.locator(".st-file .name").all_inner_texts()) == ["sheet.pdf", "todo.txt", "week1.md"]
    assert "Nothing open" in ui.page.locator(".st-tiles").inner_text()
    ui.page.locator(".st-side").get_by_label("Filter files").fill("week")
    assert ui.page.locator(".st-file .name").all_inner_texts() == ["week1.md"]
    clean(ui)


def test_tiles_open_side_by_side_up_to_four_and_markdown_reads_typeset(ui):
    for n in ("a.md", "b.md"):
        (ui.folder / "Notes" / n).write_text(f"# {n}\n\ntext of {n}\n")
    goto(ui, "study")
    ui.page.wait_for_selector(".st-file")
    page = ui.page
    page.locator(".st-file", has_text="week1.md").click()
    page.wait_for_selector(".tile")
    assert page.locator(".tile").count() == 1 and page.locator(".edbody.split textarea").count() == 1
    page.locator(".st-file", has_text="todo.txt").click()
    page.wait_for_selector(".sec-tab.on >> text=todo.txt")
    assert page.locator(".tile").count() == 1 and page.locator(".sec-tab .name").all_inner_texts() == ["week1.md", "todo.txt"]
    for name in ("week1.md", "a.md", "b.md"):
        page.locator(".st-file", has_text=name).click(modifiers=["Alt"])
        page.wait_for_selector(f".edtab >> text={name}")
    assert page.locator(".tile").count() == 4 and page.locator(".st-tiles").get_attribute("data-n") == "4"
    wk = page.locator(".tile", has_text="week1.md")
    assert wk.locator(".md h1").count() == 1 and wk.locator("textarea").count() == 0
    view = wk.locator(".seg button:visible")
    assert view.count() == 1 and view.get_attribute("aria-label") == "Read"
    view.click()
    assert page.locator(".tile", has_text="week1.md").locator(".seg button:visible").get_attribute("aria-label") == "Edit"
    assert page.locator(".tile", has_text="week1.md").locator("textarea").count() == 1
    assert page.locator(".st-file.open").count() == 4
    page.locator(".tile", has_text="b.md").locator(".x").click()
    page.wait_for_function("() => document.querySelectorAll('.tile').length === 3")
    goto(ui, "")
    goto(ui, "study")
    page.wait_for_selector(".tile")
    assert page.locator(".tile").count() == 3
    clean(ui)


def tiles_layout(page):

    return page.evaluate("""() => [...document.querySelectorAll('.tile')].map(t => { const r = t.getBoundingClientRect();
        return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height), t.querySelector('.sec-tab.on .name').textContent]; })""")


def drag_to_zone(page, src, zone):

    a = src.bounding_box()
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(a["x"] + a["width"] / 2 + 12, a["y"] + a["height"] / 2 + 12, steps=3)
    page.wait_for_selector(".study.arranging .st-drop .zone")
    z = page.locator(f".st-drop .zone[data-zone='{zone}']").bounding_box()
    page.mouse.move(z["x"] + z["width"] / 2, z["y"] + z["height"] / 2, steps=12)
    page.mouse.up()
    page.wait_for_function("() => !document.querySelector('.study.arranging')")
    page.wait_for_timeout(250)


def test_a_tab_change_in_one_section_keeps_the_editor_of_another(ui):
    (ui.folder / "Notes" / "a.md").write_text("# a\n\ntext\n")
    goto(ui, "study")
    page = ui.page
    page.wait_for_selector(".st-file")
    page.locator(".st-file", has_text="todo.txt").click()
    page.locator(".st-file", has_text="week1.md").click()
    page.locator(".st-file", has_text="a.md").click(modifiers=["Alt"])
    page.wait_for_selector(".tile[data-i='1'] .sec-tab.on >> text=a.md")
    page.locator(".tile[data-i='1'] .seg button:visible").click()
    page.locator(".tile[data-i='1'] textarea").type(" more")
    page.evaluate("window.keepTa = document.querySelector(\".tile[data-i='1'] textarea\")")
    page.locator(".tile[data-i='0'] .sec-tab", has_text="todo.txt").click()
    page.wait_for_selector(".tile[data-i='0'] .sec-tab.on >> text=todo.txt")
    assert page.evaluate("window.keepTa.isConnected && window.keepTa.value.includes(' more')")
    clean(ui)


def test_four_sections_are_arranged_by_dragging_files_and_tabs(ui):
    for n in ("a.md", "b.md", "c.md"):
        (ui.folder / "Notes" / n).write_text(f"# {n}\n")
    goto(ui, "study")
    page = ui.page
    page.wait_for_selector(".st-file")
    page.locator(".st-file", has_text="week1.md").click()
    page.wait_for_selector(".tile")
    full = tiles_layout(page)[0]
    drag_to_zone(page, page.locator(".st-file", has_text="a.md"), 3)
    lay = tiles_layout(page)
    assert [t[4] for t in lay] == ["week1.md", "a.md"] and lay[1][1] > lay[0][1] and lay[0][2] == lay[1][2] == full[2]
    drag_to_zone(page, page.locator(".st-file", has_text="b.md"), 1)
    lay = {t[4]: t for t in tiles_layout(page)}
    assert lay["b.md"][0] > lay["week1.md"][0] and lay["b.md"][1] == lay["week1.md"][1] and lay["a.md"][2] > lay["b.md"][2] * 1.8
    drag_to_zone(page, page.locator(".st-file", has_text="c.md"), 2)
    lay = {t[4]: t for t in tiles_layout(page)}
    assert len(lay) == 4 and lay["c.md"][0] < lay["a.md"][0] and lay["c.md"][1] == lay["a.md"][1] > lay["week1.md"][1]
    assert page.locator(".st-tiles").get_attribute("data-n") == "4"
    drag_to_zone(page, page.locator(".sec-tab", has_text="b.md"), 2)
    assert page.locator(".tile").count() == 3
    bottom_left = page.locator(".tile[data-i='2']")
    assert bottom_left.locator(".sec-tab .name").all_inner_texts() == ["c.md", "b.md"] and bottom_left.locator(".sec-tab.on").inner_text().startswith("b.md")
    bottom_left.locator(".sec-tab", has_text="c.md").click()
    assert bottom_left.locator(".sec-tab.on .name").inner_text() == "c.md" and "c.md" in bottom_left.locator(".md h1").inner_text()
    assert "On screen (3)" in page.locator(".st-ctx").inner_text() and "b.md" not in page.locator(".st-ctx").inner_text()
    bottom_left.locator(".sec-tab", has_text="b.md").click(button="right")
    page.get_by_role("menuitem", name="Move to top right").click()
    page.wait_for_function("() => document.querySelectorAll('.tile').length === 4")
    assert page.locator(".tile[data-i='1'] .sec-tab.on .name").inner_text() == "b.md"
    goto(ui, "")
    goto(ui, "study")
    page.wait_for_selector(".tile")
    assert {t[4] for t in tiles_layout(page)} == {"week1.md", "a.md", "b.md", "c.md"} and page.locator(".tile[data-i='3'] .sec-tab.on .name").inner_text() == "a.md"
    clean(ui)


def test_sections_resize_with_the_bars_between_them_and_tabs_close(ui):
    for n in ("a.md", "b.md"):
        (ui.folder / "Notes" / n).write_text(f"# {n}\n")
    goto(ui, "study")
    page = ui.page
    page.wait_for_selector(".st-file")
    page.locator(".st-file", has_text="week1.md").click()
    page.wait_for_selector(".tile")
    page.locator(".st-file", has_text="a.md").hover()
    page.locator(".st-file", has_text="a.md").locator(".st-own").click()
    page.wait_for_function("() => document.querySelectorAll('.tile').length === 2")
    before = tiles_layout(page)
    assert abs(before[0][2] - before[1][2]) <= 2
    bar = page.locator(".st-split.v").bounding_box()
    page.mouse.move(bar["x"] + 4, bar["y"] + 60)
    page.mouse.down()
    page.mouse.move(bar["x"] + 4 + 160, bar["y"] + 60, steps=8)
    page.mouse.up()
    after = tiles_layout(page)
    assert after[0][2] > before[0][2] + 120 and after[1][2] < before[1][2] - 120
    page.locator(".st-file", has_text="b.md").click(modifiers=["Alt"])
    page.wait_for_function("() => document.querySelectorAll('.tile').length === 3")
    assert page.locator(".st-split.h").count() == 1 and abs(tiles_layout(page)[0][2] - after[0][2]) <= 2
    page.locator(".st-split.v").dblclick()
    lay = tiles_layout(page)
    assert abs(lay[0][2] - lay[1][2]) <= 2
    page.locator(".tile[data-i='2'] .sec-tab .x").click()
    page.wait_for_function("() => document.querySelectorAll('.tile').length === 2 && !document.querySelector('.st-split.h')")
    clean(ui)


def test_file_creator_makes_typed_files_in_the_module(ui):
    goto(ui, "study")
    ui.page.wait_for_selector(".st-file")
    ui.page.locator("#newfile").click()
    dlg = ui.page.locator("dialog.creator")
    dlg.get_by_label("Name").fill("lab 2")
    dlg.get_by_label("Type").select_option("py")
    dlg.get_by_role("button", name="Create").click()
    ui.page.wait_for_selector(".edtab >> text=lab 2.py")
    made = ui.folder / "Notes" / "lab 2.py"
    assert made.exists() and "def main()" in made.read_text()
    assert "lab 2.py" in ui.page.locator(".st-file.open .name").all_inner_texts()
    ui.page.locator("#newfile").click()
    dlg = ui.page.locator("dialog.creator")
    dlg.get_by_label("Name").fill("lab 2")
    dlg.get_by_label("Type").select_option("py")
    dlg.get_by_role("button", name="Create").click()
    ui.page.wait_for_selector(".toast.err")
    assert "def main()" in made.read_text()


def test_assistant_gets_the_open_file_with_unsaved_edits_plus_what_you_hand_it(ui, tmp_path):
    sent = fake_model(ui, tmp_path, "## Tidy\n\n- point one")
    page = ui.page
    open_file(ui, "todo.txt")
    ta = page.locator(".edbody textarea")
    ta.click()
    page.keyboard.press("Control+End")
    page.keyboard.type("UNSAVED-LINE")
    assert "On screen (1)" in page.locator(".st-ctx").inner_text() and "todo.txt" in page.locator(".st-ctx").inner_text()
    ta.evaluate("t => t.setSelectionRange(0, 3)")
    page.get_by_role("button", name="+ Selection").click()
    page.get_by_role("button", name="+ Text").click()
    page.locator("dialog textarea").fill("Exercise 4: prove it.")
    page.locator("dialog").get_by_role("button", name="Add").click()
    page.get_by_role("button", name="+ File").click()
    page.locator("dialog select").select_option(f"{MOD}/Notes/week1.md")
    page.locator("dialog").get_by_role("button", name="Add").click()
    page.wait_for_function("() => document.querySelectorAll('.st-ctx .chip.ctx').length === 4")
    page.locator(".st-ask textarea").fill("Tidy this up")
    send(page)
    page.wait_for_selector(".msg.ai .md li")
    prompt = sent.read_text()
    for piece in ("UNSAVED-LINE", "with unsaved edits", "Exercise 4: prove it.", "read **slides**", "Selection from todo.txt", "Student: Tidy this up"):
        assert piece in prompt, piece
    assert (ui.folder / "Notes" / "todo.txt").read_text() == "one\ntwo\n"
    page.locator(".st-ask textarea").fill("And shorter?")
    page.keyboard.press("Control+Enter")
    page.wait_for_function("() => document.querySelectorAll('.msg.ai:not(.wait)').length === 2")
    assert "Assistant: ## Tidy" in sent.read_text() and sent.read_text().rstrip().endswith("Student: And shorter?")
    clean(ui)


def test_assistant_answers_can_be_inserted_replaced_or_saved_as_a_note(ui, tmp_path):
    fake_model(ui, tmp_path, "REVISED NOTES")
    page = ui.page
    open_file(ui, "todo.txt")
    page.locator(".st-ask textarea").fill("Rewrite")
    send(page)
    page.wait_for_selector(".msg.ai .macts")
    page.locator(".msg.ai").get_by_role("button", name="Replace file").click()
    diff = page.locator("dialog.st-diff")
    assert "-one" in diff.locator("pre").inner_text() and "+REVISED NOTES" in diff.locator("pre").inner_text()
    diff.get_by_role("button", name="Apply changes").click()
    page.wait_for_function("() => document.querySelector('.edbody textarea').value === 'REVISED NOTES'")
    page.locator(".tile").get_by_role("button", name="Revert").click()
    assert page.locator(".edbody textarea").input_value() == "one\ntwo\n"
    page.locator(".edbody textarea").click()
    page.keyboard.press("Control+End")
    page.locator(".msg.ai").get_by_role("button", name="Insert").click()
    assert page.locator(".edbody textarea").input_value() == "one\ntwo\nREVISED NOTES\n"
    assert page.locator(".msg.ai").get_by_role("button", name="Replace file").is_disabled()
    assert (ui.folder / "Notes" / "todo.txt").read_text() == "one\ntwo\n"
    page.locator(".msg.ai").get_by_role("button", name="Save as note").click()
    dlg = page.locator("dialog.creator")
    dlg.get_by_label("Name").fill("answer")
    dlg.get_by_role("button", name="Create").click()
    page.wait_for_selector(".edtab >> text=answer.md")
    assert (ui.folder / "Notes" / "answer.md").read_text() == "REVISED NOTES\n" and page.locator(".tile").count() == 2
    clean(ui)


def test_assistant_diff_refuses_a_source_changed_on_disk(ui, tmp_path):
    fake_model(ui, tmp_path, "NEW NOTES")
    page = ui.page
    open_file(ui, "todo.txt")
    page.locator(".st-ask textarea").fill("Rewrite")
    send(page)
    page.wait_for_selector(".msg.ai .macts")
    source = ui.folder / "Notes" / "todo.txt"
    source.write_text("changed outside Study\n")
    page.locator(".msg.ai").get_by_role("button", name="Replace file").click()
    page.locator("dialog.st-diff").get_by_role("button", name="Apply changes").click()
    page.wait_for_selector(".toast.err")
    assert page.locator(".edbody textarea").input_value() == "one\ntwo\n"
    assert source.read_text() == "changed outside Study\n"
    clean(ui)


def test_assistant_can_be_hidden_and_says_how_to_connect_a_model(ui):
    page = ui.page
    ui.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": "/nonexistent/claude"}
    open_file(ui, "todo.txt")
    page.locator(".st-ask textarea").fill("hello")
    send(page)
    page.wait_for_selector(".msg.ai.err")
    assert "Settings" in page.locator(".msg.ai.err").inner_text()
    page.locator("#aitoggle").click()
    assert page.locator(".st-ai").is_hidden() and page.locator(".tile").is_visible()
    page.locator("#aitoggle").click()
    assert page.locator(".st-ask textarea").is_visible()



def test_quick_menu_plans_one_job_confirms_it_and_opens_what_it_wrote(ui, tmp_path):
    import sys
    log = tmp_path / "cli.jsonl"
    fake = [sys.executable, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "fake_cli.py")]
    ui.ctx.settings.llm = {"provider": "cli", "command": fake, "model": "qwen3", "local": True, "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "# Week 2\n\nQUICK NOTES"}}
    d = ui.folder / "Lectures" / "Week 02"
    d.mkdir(parents=True)
    (d / "02 Trees.txt").write_text("Trees are graphs. " * 40)
    page = ui.page
    goto(ui, "edit/" + quote(f"{MOD}/Lectures/Week 02/02 Trees.txt", safe=""))
    page.wait_for_selector(".st-menu .chip >> text=Notes for week 2")
    assert page.locator(".st-menu .chip").all_inner_texts() == ["Notes for week 2", "Lectures, all weeks", "Study guide", "Audio guide for this note", "+ Module notes", "Open in AI tab ›"]
    page.locator(".st-menu .chip", has_text="Notes for week 2").click()
    page.wait_for_selector("dialog[open]")
    said = page.locator("dialog[open]").inner_text()
    assert "Notes for week 2?" in said and "Model: qwen3, stays on this computer." in said and "Writes Week 02.md" in said and "tokens in" in said
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert not log.exists() and not (ui.folder / "Notes" / "Lectures").exists()
    page.locator(".st-menu .chip", has_text="Notes for week 2").click()
    page.locator("dialog[open]").get_by_role("button", name="Create").click()
    page.wait_for_selector(".sec-tab >> text=Week 02.md", timeout=20000)
    assert "QUICK NOTES" in (ui.folder / "Notes" / "Lectures" / "Week 02.md").read_text() and "Trees are graphs" in json.loads(log.read_text().splitlines()[0])["stdin"]
    note = ui.folder / "Notes" / "Lectures" / "Week 02.md"
    note.write_text(note.read_text() + "\nMY EDIT\n")
    page.locator(".st-menu .chip", has_text="Notes for week 2").click()
    page.wait_for_selector("dialog[open] >> text=Rewrite notes for week 2?")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert len(log.read_text().splitlines()) == 1 and "MY EDIT" in note.read_text()
    page.locator(".st-menu .chip", has_text="Notes for week 2").click()
    page.locator("dialog[open]").get_by_role("button", name="Rewrite…").click()
    page.wait_for_selector("dialog[open] >> text=Model: qwen3, stays on this computer.")
    page.locator("dialog[open]").get_by_role("button", name="Create").click()
    for _ in range(100):
        if note.with_name("Week 02.md.bak").exists() and "MY EDIT" not in note.read_text():
            break
        page.wait_for_timeout(200)
    assert len(log.read_text().splitlines()) == 2 and "MY EDIT" not in note.read_text()
    assert "MY EDIT" in note.with_name("Week 02.md.bak").read_text()
    page.locator(".st-menu .chip", has_text="Open in AI tab").click()
    page.wait_for_selector("#ai-create")
    assert page.locator("#ai-create").get_by_label("Only this week").input_value() == "2"
    clean(ui)


def test_quick_menu_pins_the_module_notes_and_hands_over_to_the_ai_tab(ui, tmp_path):
    sent = fake_model(ui, tmp_path, "Answer.")
    open_file(ui, "todo.txt")
    page = ui.page
    page.wait_for_selector(".st-menu .chip >> text=+ Module notes")
    assert page.locator(".st-menu .chip", has_text="Notes for week").count() == 0
    page.locator(".st-menu .chip", has_text="+ Module notes").click()
    page.wait_for_selector(".st-ctx .chip.ctx >> text=Notes of CSCI.999")
    page.wait_for_selector(".st-menu .chip:disabled >> text=+ Module notes")
    page.locator(".st-ask textarea").fill("What do my notes say?")
    send(page)
    page.wait_for_selector(".msg.ai:not(.wait)")
    assert "read **slides**" in sent.read_text() and "NOTE: Notes/week1.md" in sent.read_text()
    page.locator(".st-menu .chip", has_text="Open in AI tab").click()
    page.wait_for_selector("#ai-create")
    panel = page.locator("#ai-create")
    assert "#/ai/create" in page.url and panel.get_by_label("Module").input_value() == MOD
    assert panel.get_by_role("group", name="Group").locator("button[aria-pressed=true]").inner_text() == "Per week"
    assert panel.get_by_label("Only this week").input_value() == "" and page.locator(".ai-plan").count() == 0
    clean(ui)
