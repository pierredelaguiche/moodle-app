"""Browser tests for the Chat page (a fake `claude` command streams the answer), the resizable Study panels and the menu
whose icons stay put when it collapses."""
import os
import stat
import sys
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
from test_ui import browser, goto, ui  # noqa: E402,F401  (fixtures/helpers)
from moodle_app.services.chat import Chat  # noqa: E402

FAKE = Path(__file__).resolve().parent.parent / "fake_claude.py"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="the fake command is a shell script")


@pytest.fixture
def chat(ui, tmp_path):
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir()
    exe.write_text(f"#!/bin/sh\nexec '{sys.executable}' '{FAKE}' \"$@\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    ui.app._chat = Chat(ui.ctx, ui.app.lock, exe=str(exe))
    return ui


def test_chat_streams_an_answer_in_the_module_folder_and_remembers_it(chat, tmp_path, monkeypatch):
    page = chat.page
    goto(chat, "chat")
    page.wait_for_selector(".ch-side select")
    assert "CSCI.999 Test Module" in page.locator(".ch-side select[aria-label=Project]").inner_text()
    page.locator(".ch-ask textarea").fill("What is in this folder?")
    page.keyboard.press("Enter")                                             # Enter sends, like an editor's chat
    page.wait_for_selector(".msg.me >> text=What is in this folder?")
    page.wait_for_selector(".ch-ai .md >> text=The folder has")
    assert page.locator(".ch-tool .tn").first.inner_text() == "Glob"
    page.locator(".ch-tool summary").first.click()
    assert "Notes" in page.locator(".ch-tool pre").inner_text()               # the tool's output, on demand
    assert page.locator(".ch-ai .katex").count() == 1                        # maths typeset
    page.wait_for_selector(".ch-ai .minfo >> text=$0.0123")
    assert page.locator(".ch-bar h1").inner_text() == "What is in this folder?"
    assert page.locator(".ch-item").count() == 1
    # what Claude may do: picked per conversation; the dangerous one says so
    page.locator(".ch-opts select").first.select_option("run")
    page.wait_for_selector(".ch-warn")
    # another project: a folder from anywhere on the computer
    proj = tmp_path / "my-app"
    proj.mkdir()
    (proj / "main.py").write_text("print('hi')\n")
    monkeypatch.setenv("MOODLE_APP_BROWSE_ROOTS", str(tmp_path))               # the picker may list only inside its roots
    page.get_by_role("button", name="+ Add folder").click()
    page.wait_for_selector("dialog.picker .pick-dir")
    page.locator("dialog.picker .pick-dir").first.click()                    # the root (tmp_path) ...
    page.locator("dialog.picker .pick-dir", has_text="my-app").click()       # ... then the project, by clicking
    page.get_by_role("button", name="Add this folder").click()
    page.wait_for_selector(".ch-path >> text=my-app")
    assert page.locator(".ch-item").count() == 0                             # conversations belong to their project
    page.locator(".ch-ask textarea").fill("and here?")
    page.get_by_role("button", name="Send").click()
    page.wait_for_selector(".ch-ai .md >> text=main.py")
    # leave and come back: the project and its conversation are still there
    goto(chat, "")
    goto(chat, "chat")
    page.wait_for_selector(".ch-ai .md >> text=main.py")
    errs = [e for e in page.errors if e[0] == "pageerror"]
    assert errs == []


def test_study_side_panels_resize_and_keep_their_width(ui):
    page = ui.page
    goto(ui, "edit")
    page.wait_for_selector(".st-grip.l")
    w0 = page.locator(".st-side").bounding_box()["width"]
    g = page.locator(".st-grip.l").bounding_box()
    page.mouse.move(g["x"] + 4, 300)
    page.mouse.down()
    page.mouse.move(g["x"] + 104, 300, steps=4)
    page.mouse.up()
    assert abs(page.locator(".st-side").bounding_box()["width"] - (w0 + 100)) <= 2
    a0 = page.locator(".st-ai").bounding_box()["width"]
    g = page.locator(".st-grip.r").bounding_box()
    page.mouse.move(g["x"] + 4, 300)
    page.mouse.down()
    page.mouse.move(g["x"] - 76, 300, steps=4)
    page.mouse.up()
    assert abs(page.locator(".st-ai").bounding_box()["width"] - (a0 + 80)) <= 2
    page.reload()
    page.wait_for_selector(".st-grip.l")
    assert abs(page.locator(".st-side").bounding_box()["width"] - (w0 + 100)) <= 2      # kept
    page.locator(".st-grip.l").dblclick()
    assert abs(page.locator(".st-side").bounding_box()["width"] - 236) <= 2              # double-click: the default
    # the per-file "open beside" button stays in its row (it once took the look of the slide-over panel)
    row = page.locator(".st-file").first
    row.hover()
    rb, bb = row.bounding_box(), row.locator(".st-own").bounding_box()
    assert rb["x"] <= bb["x"] and bb["x"] + bb["width"] <= rb["x"] + rb["width"] + 1


def test_menu_icons_stay_put_when_it_collapses(ui):
    page = ui.page
    spots = "() => [...document.querySelectorAll('#nav .navitem svg, #palbtn svg, #helpbtn svg, #more svg, #side .logo')].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y)]; })"
    before = page.evaluate(spots)
    page.keyboard.press("[")
    page.wait_for_timeout(80)
    during = page.evaluate(spots)
    page.wait_for_timeout(300)
    after = page.evaluate(spots)
    assert before == during == after
    assert page.locator("#side").bounding_box()["width"] == 56
    page.keyboard.press("[")
    page.wait_for_timeout(300)
    assert page.evaluate(spots) == before


def test_model_chat_confirms_the_model_then_answers_from_the_files_you_add(ui, tmp_path):
    """Model chat: pick the engine, add context files, confirm once (the model and where the text goes), get an answer; Claude Code stays available."""
    import json
    from moodle_app import config
    log = tmp_path / "cli.jsonl"
    s = ui.ctx.settings
    cfg = json.loads(s.config_path.read_text())
    cfg["llm"] = {"provider": "claude_cli", "model": "haiku", "tasks": {"chat": {"provider": "cli", "command": [sys.executable, str(FAKE.parent / "fake_cli.py")], "model": "qwen3", "local": True,
                  "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "It says 42, from week1."}}}}
    s.config_path.write_text(json.dumps(cfg))
    s.llm = config.load(s.home).llm
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir()
    exe.write_text(f"#!/bin/sh\nexec '{sys.executable}' '{FAKE}' \"$@\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    ui.app._chat = Chat(ui.ctx, ui.app.lock, exe=str(exe), ai=ui.app.ai)
    note = ui.folder / "Notes" / "week1.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("The answer is 42.")
    page = ui.page
    goto(ui, "chat")
    page.wait_for_selector(".ch-side select[aria-label=Engine]")
    assert page.locator(".ch-side select[aria-label=Engine]").input_value() == "claude_code"              # auto: Claude Code is found
    page.locator(".ch-side select[aria-label=Engine]").select_option("model")
    page.wait_for_selector(".ch-hello >> text=Add files as context")
    page.get_by_role("button", name="Add context…").click()
    page.wait_for_selector("dialog .ch-ctx label")
    page.locator("dialog .ch-ctx label", has_text="week1.md").locator("input").check()
    page.screenshot(path="/tmp/shots/chat_context.png")
    page.get_by_role("button", name="Use these").click()
    page.wait_for_selector("button >> text=Context: 1 file")
    assert "Answers with qwen3, stays on this computer" in page.locator(".ch-where").inner_text()
    page.locator(".ch-ask textarea").fill("What is the answer?")
    page.keyboard.press("Enter")
    page.wait_for_selector("dialog[open]")
    assert "Send to qwen3?" in page.locator("dialog[open]").inner_text() and not log.exists()               # nothing sent before the confirm
    page.locator("dialog[open]").get_by_role("button", name="Send").click()
    page.wait_for_selector(".ch-ai .md >> text=It says 42")
    assert "The answer is 42." in json.loads(log.read_text().splitlines()[0])["stdin"]
    assert page.locator(".ch-bar .pill").inner_text() == "Model chat"
    page.screenshot(path="/tmp/shots/chat_model.png")
    page.locator(".ch-ask textarea").fill("again")
    page.keyboard.press("Enter")                                                                          # asked once per model: no second confirm
    page.wait_for_selector(".ch-ai >> nth=1")
    assert page.locator("dialog[open]").count() == 0
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors
