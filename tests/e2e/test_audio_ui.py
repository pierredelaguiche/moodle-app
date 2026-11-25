"""Browser tests for audio guides: the AI tab's Audio guide panel and the Study quick menu. A fake command answers as the model and a
mock TTS server speaks; nothing is sent anywhere without the confirm that names the model and says where the text goes."""
import json
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

pw = pytest.importorskip("playwright.sync_api")
from mock_tts import MockTTS  # noqa: E402
from moodle_app import config  # noqa: E402
from test_ui import browser, goto, ui  # noqa: E402,F401  (fixtures/helpers)

MOD = "CSCI.999 Test Module"
FAKE_CLI = [sys.executable, str(Path(__file__).resolve().parent.parent / "fake_cli.py")]
SHOTS = Path("/tmp/shots")


@pytest.fixture
def voice(ui, tmp_path):
    """A note to speak, a fake local model for the script, and the mock voice server."""
    m = MockTTS().start()
    log = tmp_path / "cli.jsonl"
    s = ui.ctx.settings                                   # in config.json, so saving the voice from the page (which reloads it) keeps them
    cfg = json.loads(s.config_path.read_text())
    cfg["llm"] = {"provider": "cli", "command": FAKE_CLI, "model": "qwen3", "local": True,
                  "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "Welcome to week three.\n\nThe energy is E equals m c squared.\n\nIn short, energy and mass are linked."}}
    cfg["tts"] = {"provider": "container", "base_url": m.base, "format": "wav", "minutes": 2}
    s.config_path.write_text(json.dumps(cfg))
    fresh = config.load(s.home)
    s.llm, s.tts = fresh.llm, fresh.tts
    note = ui.folder / "Notes" / "Lectures" / "Week 03.md"
    note.parent.mkdir(parents=True)
    note.write_text("# Week 3\n\n## Energy\nThe energy is $E = mc^2$.\n")
    ui.tts, ui.llm_log, ui.note = m, log, note
    SHOTS.mkdir(exist_ok=True)
    yield ui
    m.stop()


def test_study_quick_menu_confirms_then_writes_the_script_and_the_audio(voice):
    ui, page = voice, voice.page
    goto(ui, "edit/" + quote(f"{MOD}/Notes/Lectures/Week 03.md", safe=""))
    page.wait_for_selector(".st-menu .chip >> text=Audio guide for this note")
    page.locator(".st-menu .chip", has_text="Audio guide for this note").click()
    page.wait_for_selector("dialog[open]")
    said = page.locator("dialog[open]").inner_text()
    assert "Create audio guide?" in said and "Script: qwen3, stays on this computer" in said
    assert "Speech: container, stays on this computer" in said and "of audio, ready in about" in said and "improves after the first piece" in said
    assert "Writes Week 03 - script.md and Week 03.wav in Notes/Audio" in said
    page.screenshot(path=str(SHOTS / "study_audio_confirm.png"))
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert not ui.llm_log.exists() and not ui.tts.requests and not (ui.folder / "Notes" / "Audio").exists()     # nothing sent, nothing written
    page.locator(".st-menu .chip", has_text="Audio guide for this note").click()
    page.locator("dialog[open]").get_by_role("button", name="Create").click()
    page.wait_for_selector(".sec-tab >> text=Week 03.wav", timeout=30000)                      # the audio opens beside the note
    page.wait_for_selector(".edbody audio")
    assert (ui.folder / "Notes" / "Audio" / "Week 03 - script.md").read_text().count("energy and mass") == 1 and (ui.folder / "Notes" / "Audio" / "Week 03.wav").stat().st_size > 1000
    assert "E = mc^2" in json.loads(ui.llm_log.read_text().splitlines()[0])["stdin"] and ui.tts.requests
    page.screenshot(path=str(SHOTS / "study_audio_done.png"))
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


def test_ai_tab_audio_guide_plan_confirm_progress_and_player(voice):
    ui, page = voice, voice.page
    goto(ui, "ai")
    page.wait_for_selector("#ai-create")
    page.locator("#ai-create .seg button", has_text="Audio guide").click()
    page.wait_for_selector("#ai-create select[aria-label='Source']")
    assert page.locator("#ai-create select[aria-label='Voice']").input_value() == "af_heart"
    assert page.locator("#ai-create input[aria-label='Minutes']").input_value() == "2"
    page.locator("#ai-create select[aria-label='Source']").select_option(f"{MOD}/Notes/Lectures/Week 03.md")
    page.locator("#ai-create button", has_text="Show plan").click()
    page.wait_for_selector("#ai-create .conn-line >> text=Speech:")
    lines = page.locator("#ai-create .conn-line").all_inner_texts()
    assert lines[0].startswith("Script: will be written") and "qwen3, stays on this computer" in lines[0]
    assert "of audio" in lines[1] and "stays on this computer" in lines[1]
    page.screenshot(path=str(SHOTS / "ai_audio_plan.png"))
    page.locator("#ai-create select[aria-label='Voice']").select_option("bf_emma")             # saved per user, with its language
    page.locator("#ai-create input[aria-label='Speed']").fill("1.25")
    page.locator("#ai-create input[aria-label='Speed']").dispatch_event("change")
    page.wait_for_timeout(400)
    assert ui.ctx.settings.tts["voice"] == "bf_emma" and ui.ctx.settings.tts["speed"] == 1.25 and ui.ctx.settings.tts["lang"] == "en"
    page.locator("#ai-create button.primary", has_text="Create audio guide").click()
    page.wait_for_selector("dialog[open]")
    assert "Script: qwen3, stays on this computer" in page.locator("dialog[open]").inner_text() and not ui.tts.requests
    page.locator("dialog[open]").get_by_role("button", name="Create").click()
    page.wait_for_selector("#ai-lib .ai-gen >> text=Week 03.wav", timeout=30000)
    assert {r["voice"] for r in ui.tts.requests} == {"bf_emma"} and {r["speed"] for r in ui.tts.requests} == {1.25}
    assert page.locator("#ai-lib").inner_text().count("Audio guides") == 1
    page.locator("#ai-lib .ai-gen", has_text="Week 03.wav").get_by_role("button", name="Play").click()
    page.wait_for_selector("#ai-lib .ai-player audio")
    assert page.locator("#ai-lib .ai-player audio").get_attribute("src").startswith("blob:")
    page.screenshot(path=str(SHOTS / "ai_audio_library.png"), full_page=True)
    # an edited script is kept, and only spoken
    script = ui.folder / "Notes" / "Audio" / "Week 03 - script.md"
    script.write_text(script.read_text() + "\nMy own closing line.\n")
    page.locator("#ai-create button", has_text="Show plan").click()
    page.wait_for_selector("#ai-create .conn-line >> text=edited by you: kept")
    page.wait_for_selector("#ai-create button >> text=Make audio from script")
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors


def test_settings_voice_card_tests_the_voice_and_lists_voices_by_language(voice):
    ui, page = voice, voice.page
    goto(ui, "settings")
    page.wait_for_selector("section.conn[data-id='voice']")
    card = page.locator("section.conn[data-id='voice']")
    assert "Ready" in card.inner_text() and "Speed not measured yet" in card.inner_text()
    card.get_by_role("button", name="Test voice").click()
    page.wait_for_selector("section.conn[data-id='voice'] .conn-line >> text=s per second of audio")
    assert ui.tts.requests and "Speed not measured yet" not in card.inner_text()
    card.get_by_role("button", name="Voice options").click()
    page.wait_for_selector("#set-Voice select[aria-label='Voice'] optgroup", state="attached")
    groups = page.locator("#set-Voice select[aria-label='Voice'] optgroup").evaluate_all("els => els.map(e => e.label)")
    assert groups[:2] == ["English · American", "English · British"] and any(g.startswith("French") for g in groups)
    page.screenshot(path=str(SHOTS / "settings_voice.png"), full_page=True)
    assert [e for e in page.errors if e[0] in ("pageerror", "error")] == [], page.errors
