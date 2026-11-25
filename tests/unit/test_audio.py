"""Audio guides (docs/ARCHITECTURE.md, "The AI layer"): chunking and joining, the engines and their order, the script and speech jobs
(cancel, resume, manifest protection), the time estimate, and the endpoints. A mock TTS server and a fake model: no network."""
import io
import json
import sys
import types
import urllib.parse
import wave
import importlib.machinery

import pytest

from mock_tts import MockTTS, tone
from moodle_app import config
from moodle_app.llm.providers import Provider, Result
from moodle_app.services import audio as audio_service
from moodle_app.services.context import Cancelled
from moodle_app.tts import providers as tts
from moodle_app.web import server
from test_web import req, wait_job, web  # noqa: F401  (fixtures/helpers)

SOURCE = ("---\nmodule: M\n---\n\n# Week 3\n\n## Key ideas\nThe energy is $E = mc^2$ and a tolerance of $10^{-3}$.\n\n"
          "## Derivation\nStart with $x^2 + 2x = 0$, then factor it.\n\n## Summary\nEverything follows from the definition.\n")


def test_design_engine_sends_a_voice_description(mock):
    e = tts.DesignEngine(mock.base, fmt="wav", presets={"calm": "A quiet, slow voice."})
    assert tts.wav_seconds(e.speak("x" * 200, "calm", 1.0)) == pytest.approx(10.0, abs=0.01)
    assert mock.requests[0] == {"model": tts.DESIGN_MODEL, "input": "x" * 200, "response_format": "wav", "speed": 1.0, "instruct": "A quiet, slow voice."}
    e.speak("hi", "A deep, gravelly storyteller.")                                          # free text is the description itself
    assert mock.requests[1]["instruct"] == "A deep, gravelly storyteller."
    e.speak("hi", "af_heart")                                                               # the app's default Kokoro voice: the first preset
    assert mock.requests[2]["instruct"] == tts.DESIGN_PRESETS["narrator"]
    assert e.voices() == ["narrator", "lecturer", "bright", "calm"] and e.where == "stays on this computer"
    seeded = tts.DesignEngine(mock.base, fmt="wav", field="voice_description", seed=7)
    seeded.speak("hi", "narrator")
    assert mock.requests[3]["voice_description"] == tts.DESIGN_PRESETS["narrator"] and mock.requests[3]["seed"] == 7 and "instruct" not in mock.requests[3]
    assert e.key != tts.DesignEngine(mock.base, fmt="wav", presets={"calm": "Changed."}).key   # a new description is new audio
    mp3 = tts.DesignEngine(mock.base, fmt="mp3")
    mp3._open = lambda req, timeout: tone(0.1)                                              # a server that ignores response_format and sends WAV
    with pytest.raises(tts.TTSError, match="answered with WAV audio but Audio file is MP3"):
        mp3.speak("hi", "narrator")
    with pytest.raises(tts.TTSError, match="No voice-design server address"):
        tts.DesignEngine("")


def test_make_engine_design_is_chosen_only_by_provider(mock):
    cfg = {"provider": "design", "design_url": mock.base, "presets": {"calm": "A quiet voice."}}
    e = tts.make_engine(cfg, env={})
    assert isinstance(e, tts.DesignEngine) and e.fmt == "wav" and "calm" in e.voices()
    assert tts.make_engine({"provider": "design"}, env={"TTS_DESIGN_URL": mock.base}).base_url == mock.base
    with pytest.raises(tts.TTSError, match="No voice-design server address"):
        tts.make_engine({"provider": "design"}, env={})
    assert not isinstance(tts.make_engine({"base_url": mock.base, "design_url": mock.base}, env={}), tts.DesignEngine)   # auto ignores it
    assert any("voice-design server" in line for line in tts.diagnose(cfg, env={}))


class FakeLLM(Provider):
    name, model, remote = "fake", "fake-1", False

    def __init__(self):
        self.calls = []

    def complete(self, system, prompt, max_tokens):
        self.calls.append(prompt)
        return Result(f"Spoken part {len(self.calls)}. x squared plus two x.", 100, 50)


@pytest.fixture
def mock():
    m = MockTTS().start()
    yield m
    m.stop()


@pytest.fixture
def env(web, mock):  # noqa: F811
    """The web fixture with a note to speak, a fake model for `audio_script` and the mock voice server configured."""
    web.mock_tts, web.llm = mock, FakeLLM()
    web.ctx.settings.tts = {"provider": "container", "base_url": mock.base, "format": "wav"}
    web.app.ai.provider = lambda task=None, cached=True: web.llm
    web.module = web.app.ai.modules()[0]
    note = web.ctx.root / web.module / "Notes" / "Lectures" / "Week 03.md"
    note.parent.mkdir(parents=True)
    note.write_text(SOURCE)
    web.note_rel = f"{web.module}/Notes/Lectures/Week 03.md"
    web.script_rel = f"{web.module}/Notes/Audio/Week 03 - script.md"
    web.audio = web.app.ai.audio
    web.seen = []
    web.ctx.progress = lambda done, total: web.seen.append((done, total))
    web.details = []
    web.ctx.detail = web.details.append
    return web


def write_script(env, text="First paragraph here.\n\nSecond paragraph here.\n\nThird paragraph here.\n"):
    f = env.ctx.root / env.script_rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return f


# ---------------------------------------------------------------- pieces
def test_chunks_follow_paragraphs_and_never_exceed_the_limit():
    text = "# Title\n\nShort one.\n\n" + ("A long sentence about nothing. " * 120) + "\n\n- a bullet\n"
    pieces = tts.chunk_script(text, 1500)
    assert pieces[0] == "Title" and pieces[1] == "Short one." and pieces[-1] == "a bullet"      # markers are not spoken
    assert all(0 < len(p) <= 1500 for p in pieces) and len(pieces) >= 4
    assert all(p.endswith(".") for p in pieces[2:-1])                                          # cut at sentence ends
    assert tts.chunk_script("x" * 4000, 1500) and all(len(p) <= 1500 for p in tts.chunk_script("x" * 4000, 1500))


def test_join_wav_and_mp3():
    joined = tts.join([tone(1.0), tone(0.5)], "wav")
    with wave.open(io.BytesIO(joined)) as w:
        assert abs(w.getnframes() / w.getframerate() - 1.5) < 0.01
    tag = b"ID3\x04\x00\x00\x00\x00\x00\x05" + b"xxxxx"
    mp3 = tts.join([tag + b"\xff\xfbAAA", tag + b"\xff\xfbBBB"], "mp3")
    assert mp3 == tag + b"\xff\xfbAAA" + b"\xff\xfbBBB"                                        # the second tag is dropped
    with pytest.raises(tts.TTSError):
        tts.join([tone(1.0), tone(1.0, rate=16000)], "wav")


def test_voices_are_grouped_by_language_and_accent():
    g = tts.group_voices(["bf_emma", "af_heart", "ff_siwis", "am_adam"])
    assert [(x["lang"], x["accent"], x["voices"]) for x in g] == [("English", "American", ["af_heart", "am_adam"]), ("English", "British", ["bf_emma"]),
                                                                   ("French", "French", ["ff_siwis"])]


# ---------------------------------------------------------------- engines
def test_container_engine_speaks_lists_voices_and_knows_where_text_goes(mock):
    e = tts.ContainerEngine(mock.base, "kokoro", "wav")
    assert tts.wav_seconds(e.speak("x" * 200, "bf_emma", 1.0)) == pytest.approx(10.0, abs=0.01)
    assert mock.requests[0] == {"model": "kokoro", "input": "x" * 200, "voice": "bf_emma", "response_format": "wav", "speed": 1.0}
    assert "af_heart" in e.voices() and e.where == "stays on this computer"
    assert tts.ContainerEngine("http://kokoro:8880/v1").remote is False                    # a compose service name
    assert tts.ContainerEngine("http://voice.example.com/v1").where == "sent to voice.example.com"
    assert tts.ContainerEngine("http://voice.example.com/v1", local=True).remote is False   # tts.local says so
    mock.fail_on = {len(mock.requests) + 2}
    e.speak("one", "af_heart")
    with pytest.raises(tts.TTSError, match="HTTP 500"):
        e.speak("two", "af_heart")


def _fake_kokoro(monkeypatch, with_numpy_audio=True):
    """Stand-ins for the `[audio]` extra: `kokoro.KPipeline` and `soundfile.write`."""
    import numpy as np
    k, sf = types.ModuleType("kokoro"), types.ModuleType("soundfile")
    k.__spec__, sf.__spec__ = importlib.machinery.ModuleSpec("kokoro", None), importlib.machinery.ModuleSpec("soundfile", None)

    class KPipeline:
        def __init__(self, lang_code):
            self.lang = lang_code

        def __call__(self, text, voice, speed):
            yield "g", "p", np.zeros(2400, dtype="float32")
            yield "g", "p", np.zeros(2400, dtype="float32")

    def write(buf, data, rate, format=None, subtype=None):
        with wave.open(buf, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes(b"\x00\x00" * len(data))
    k.KPipeline, sf.write = KPipeline, write
    monkeypatch.setitem(sys.modules, "kokoro", k)
    monkeypatch.setitem(sys.modules, "soundfile", sf)


def test_auto_tries_the_container_then_in_process_then_says_not_set_up(mock, monkeypatch):
    cfg = {"base_url": mock.base, "format": "wav"}
    assert isinstance(tts.make_engine(cfg, env={}), tts.ContainerEngine)                   # 1. the container answers
    assert tts.make_engine({}, env={"TTS_BASE_URL": mock.base}).base_url == mock.base        # ...also from $TTS_BASE_URL
    mock.down = True
    monkeypatch.setitem(sys.modules, "kokoro", None)                                        # not installed
    with pytest.raises(tts.TTSError, match=r"Voice: not set up.*nothing answers.*\[audio\]"):
        tts.make_engine(cfg, env={})
    pytest.importorskip("numpy")
    _fake_kokoro(monkeypatch)
    e = tts.make_engine(cfg, env={})                                                        # 2. the container is down: in-process
    assert isinstance(e, tts.InProcessEngine) and e.fmt == "wav" and e.remote is False
    assert tts.wav_seconds(e.speak("hello", "af_heart", 1.0)) == pytest.approx(0.2, abs=0.01)
    assert e.voices() == tts.BUNDLED_VOICES and "af_heart" in e.voices()
    assert isinstance(tts.make_engine({"provider": "inprocess"}, env={}), tts.InProcessEngine)
    with pytest.raises(tts.TTSError):
        tts.make_engine({"provider": "container"}, env={})                                  # explicit container, no address
    with pytest.raises(tts.TTSError, match="Unknown voice provider"):
        tts.make_engine({"provider": "nope"}, env={})


# ---------------------------------------------------------------- step 1: the script
def test_script_is_written_section_by_section_with_the_maths_rule_and_no_merge(env):
    env.ctx.settings.tts["part_chars"] = 70                                               # the source is cut into several requests
    env.ctx.settings.tts["lang"] = "fr"
    env.audio.script_job(env.note_rel, minutes=3)()
    calls = env.llm.calls
    assert len(calls) >= 3 and not any("Merge" in c for c in calls)                         # section by section, then nothing else
    assert all("ten to the minus three" in c and "never output LaTeX" in c.lower() or "Never output LaTeX" in c for c in calls)
    assert all("French" in c for c in calls)                                                 # the prompt follows the chosen language
    assert "Begin with one sentence" in calls[0] and "short recap" not in calls[0]
    assert "short recap" in calls[-1] and all("do not conclude" in c for c in calls[:-1])
    assert "(part 1 of" in calls[0] and "$E = mc^2$" in "".join(calls)                       # each part carries its own piece of the source
    f = env.ctx.root / env.script_rel
    text = f.read_text()
    assert text.startswith("---\n") and f"source: {env.note_rel}" in text and "model: fake-1" in text and "minutes: 3" in text
    assert "Spoken part 1." in text and "Spoken part %d." % len(calls) in text
    m = env.ctx.notes_manifest.get(env.script_rel)
    assert m and m["version"] == audio_service.VERSION
    assert env.seen[-1] == (len(calls), len(calls))


def test_script_is_protected_like_a_note(env):
    env.audio.script_job(env.note_rel)()
    n = len(env.llm.calls)
    env.audio.script_job(env.note_rel)()                                                    # unchanged source: up to date, nothing asked
    assert len(env.llm.calls) == n
    f = env.ctx.root / env.script_rel
    f.write_text(f.read_text() + "\nMy own addition.\n")
    with pytest.raises(ValueError, match="edited by you"):
        env.audio.script_job(env.note_rel)
    env.audio.script_job(env.note_rel, force=True)()                                         # Rewrite: the old script is kept as .bak
    assert "My own addition." in f.with_name(f.name + ".bak").read_text() and "My own addition." not in f.read_text()
    (env.ctx.root / env.note_rel).write_text(SOURCE + "\n## More\nNew material.\n")        # a changed source makes it out of date, not kept
    before = len(env.llm.calls)
    env.audio.script_job(env.note_rel)()
    assert len(env.llm.calls) > before


# ---------------------------------------------------------------- step 2: the speech
def test_speech_pieces_are_joined_with_progress_and_a_measured_speed(env, monkeypatch):
    write_script(env)
    monkeypatch.setattr(audio_service.tts, "timed", lambda fn, *a: (fn(*a), 0.5))          # a fixed engine: 0.5 s per piece
    env.audio.speak_job(env.script_rel)()
    out = env.ctx.root / f"{env.module}/Notes/Audio/Week 03.wav"
    assert len(env.mock_tts.requests) == 3 and {r["voice"] for r in env.mock_tts.requests} == {"af_heart"}
    with wave.open(str(out)) as w:
        assert w.getnframes() / w.getframerate() == pytest.approx(3.2, abs=0.05)
    assert env.seen == [(1, 3), (2, 3), (3, 3)]
    assert "of audio" in env.details[0] and "left" in env.details[0] and "left" not in env.details[-1]
    m = env.ctx.notes_manifest.get(f"{env.module}/Notes/Audio/Week 03.wav")
    assert m and m["version"] == audio_service.SPEECH_VERSION
    assert not list((env.ctx.settings.home / "cache" / "tts").glob("*"))                      # pieces are only kept for resuming
    env.audio.speak_job(env.script_rel)()                                                    # nothing changed: nothing spoken again
    assert len(env.mock_tts.requests) == 3


def test_mp3_is_the_container_default(env):
    env.ctx.settings.tts.pop("format")
    write_script(env)
    env.audio.speak_job(env.note_rel)()                                                      # the note itself names its script
    out = env.ctx.root / f"{env.module}/Notes/Audio/Week 03.mp3"
    data = out.read_bytes()
    assert data.startswith(b"ID3") and data.count(b"ID3") == 1 and data.count(b"\xff\xfb\x90\x00") == 3


def test_cancel_between_pieces_then_resume_skips_what_is_done(env):
    write_script(env)
    asked = []
    env.ctx.check = lambda: (asked.append(1), (_ for _ in ()).throw(Cancelled()) if len(asked) == 3 else None)[0]
    with pytest.raises(Cancelled):
        env.audio.speak_job(env.script_rel)()
    assert len(env.mock_tts.requests) == 2                                                   # pieces 1 and 2 were spoken before the stop
    assert not (env.ctx.root / f"{env.module}/Notes/Audio/Week 03.wav").exists()
    env.ctx.check = lambda: None
    env.audio.speak_job(env.script_rel)()
    assert len(env.mock_tts.requests) == 3                                                   # only the missing piece was asked for
    assert (env.ctx.root / f"{env.module}/Notes/Audio/Week 03.wav").is_file()


def test_a_failed_piece_stops_the_run_and_resumes_later(env):
    write_script(env)
    env.mock_tts.fail_on = {2}
    with pytest.raises(tts.TTSError):
        env.audio.speak_job(env.script_rel)()
    env.mock_tts.fail_on = set()
    env.audio.speak_job(env.script_rel)()
    assert [r["input"] for r in env.mock_tts.requests] == ["First paragraph here.", "Second paragraph here.", "Second paragraph here.", "Third paragraph here."]


def test_audio_that_is_not_ours_is_never_replaced_unasked(env):
    write_script(env)
    mine = env.ctx.root / f"{env.module}/Notes/Audio/Week 03.wav"
    mine.write_bytes(tone(0.1))
    with pytest.raises(ValueError, match="not made by this app"):
        env.audio.speak_job(env.script_rel)
    env.audio.speak_job(env.script_rel, force=True)()
    assert mine.with_name(mine.name + ".bak").is_file() and len(mine.read_bytes()) > len(tone(0.1))
    (env.ctx.root / env.module / "Notes" / "Lectures" / "Week 04.md").write_text("No script yet.")
    with pytest.raises(ValueError, match="write the script first"):
        env.audio.speak_job(f"{env.module}/Notes/Lectures/Week 04.md")


def test_an_edited_script_is_spoken_as_edited(env):
    env.audio.script_job(env.note_rel)()
    f = env.ctx.root / env.script_rel
    f.write_text("Only this sentence.\n")
    env.audio.speak_job(env.script_rel)()
    assert [r["input"] for r in env.mock_tts.requests] == ["Only this sentence."]


# ---------------------------------------------------------------- the estimate
def test_estimate_text_and_the_measured_speed_factor(env, monkeypatch):
    write_script(env, "word " * 400 + "\n")                                                  # 2,000 characters: about 2 minutes of audio
    p = env.audio.plan(env.note_rel)
    assert "~2 min of audio" in p["speech"]["text"] and "(estimate improves after the first piece)" in p["speech"]["text"]
    assert p["speech"]["measured"] is False
    monkeypatch.setattr(audio_service.tts, "timed", lambda fn, *a: (fn(*a), 4.0))          # the sentence takes 4 s to make
    c = env.audio.check()                                                                    # Test voice: 1 sample sentence, 2.9 s long at 100 chars/s
    assert c["measured"] is True and c["factor"] == pytest.approx(4.0 / c["audio_seconds"], rel=0.02)
    p = env.audio.plan(env.note_rel)
    assert p["speech"]["measured"] is True and "estimate improves" not in p["speech"]["text"]
    assert "ready in about" in p["speech"]["text"] and p["speech"]["gen_s"] == pytest.approx(p["speech"]["audio_s"] * c["factor"], rel=0.01)
    first = c["factor"]
    monkeypatch.setattr(audio_service.tts, "timed", lambda fn, *a: (fn(*a), 2.0))
    again = env.audio.check()                                                                # a running average of both measurements
    assert again["factor"] == pytest.approx((first + 2.0 / again["audio_seconds"]) / 2, rel=0.02)
    assert env.audio.check(preview=True)["audio"]                                            # the preview comes back as audio, nothing is saved
    assert not list((env.ctx.root / env.module / "Notes" / "Audio").glob("*.wav"))


def test_plan_names_the_model_and_the_engine_and_survives_a_missing_voice(env):
    p = env.audio.plan(env.note_rel, minutes=5)
    assert p["script"]["runs"] and p["script"]["target"]["model"] == "fake-1" and p["script"]["out_tokens"] > 1000 and p["minutes"] == 5
    assert p["speech"]["target"]["where"] == "stays on this computer" and p["speech"]["target"]["voice"] == "af_heart" and p["script_rel"] == env.script_rel
    env.ctx.settings.tts = {"provider": "container", "base_url": ""}
    p = env.audio.plan(env.note_rel)
    assert p["speech"]["ok"] is False and "voice server" in p["speech"]["error"] and p["script"]["runs"]          # the script step can still be planned


# ---------------------------------------------------------------- the pages
def test_endpoints_follow_the_page_rules_and_run_as_jobs(env):
    paths = ["/api/ai/audio/script", "/api/ai/audio/speak", "/api/ai/tts/check"]
    assert all(p in server.Handler.LLM_PATHS for p in paths)
    for p in paths:
        assert req(env, p, {"rel": env.note_rel}, page="files")[0] == 403
    assert req(env, "/api/ai/audio/script", {"rel": env.note_rel}, page="settings")[0] == 403              # Settings may only test the voice
    assert req(env, "/api/ai/tts/check", {}, page="study")[0] == 403
    assert req(env, "/api/ai/tts/check", {}, page="settings")[0] == 200
    s, plan = req(env, "/api/ai/audio/plan", {"rel": env.note_rel}, page="study")
    assert s == 200 and plan["script"]["runs"]
    s, st = req(env, "/api/ai/audio/state", {}, page="ai")
    assert st["ok"] and any(g["accent"] == "British" for g in st["voices"])
    s, j = req(env, "/api/ai/audio/script", {"rel": env.note_rel, "minutes": 2}, page="study")
    assert s == 200 and wait_job(env)["state"] == "done"
    s, j = req(env, "/api/ai/audio/speak", {"rel": env.script_rel, "voice": "bf_emma", "speed": 1.25}, page="ai")
    done = wait_job(env)
    assert done["state"] == "done" and env.mock_tts.requests[-1]["voice"] == "bf_emma" and env.mock_tts.requests[-1]["speed"] == 1.25
    audio_rel = f"{env.module}/Notes/Audio/Week 03.wav"
    s, f = req(env, "/api/file?rel=" + urllib.parse.quote(audio_rel))
    assert f["kind"] == "audio" and f["editable"] is False
    s, raw = req(env, "/api/raw?rel=" + urllib.parse.quote(audio_rel))
    assert s == 200 and raw[:4] == b"RIFF"
    s, g = req(env, "/api/ai/generated", {}, page="ai")
    kinds = {x["name"]: x["kind"] for m in g["modules"] for x in m["notes"]}
    assert kinds["Week 03 - script.md"] == "script" and kinds["Week 03.wav"] == "audio"
    assert "media-src 'self' blob:" in server.CSP


def test_scripts_are_not_notes_for_the_assistant_or_the_tracker(env):
    from moodle_app.services import tracker
    env.audio.script_job(env.note_rel)()
    assert not any("Audio" in r for r in env.app.ai.module_notes(env.module))
    assert env.note_rel in env.app.ai.module_notes(env.module)
    assert not any(v.endswith("script.md") for v in tracker.notes_by_source(env.ctx, env.module).values())


def test_voice_settings_are_validated_and_the_voice_shows_in_connections(env):
    where = {"tts.provider": "container", "tts.base_url": env.mock_tts.base, "tts.format": "wav"}
    assert req(env, "/api/settings", {"changes": where})[0] == 200
    ok = {"tts.speed": 0.85, "tts.voice": "bf_emma", "tts.lang": "en", "tts.minutes": 12}
    assert req(env, "/api/settings", {"changes": ok})[0] == 200
    assert env.ctx.settings.tts["speed"] == 0.85 and env.audio.cfg()["voice"] == "bf_emma"
    for bad in ({"tts.speed": 3}, {"tts.minutes": 0}, {"tts.lang": "xx"}, {"tts.base_url": "ftp://x"}, {"tts.format": "ogg"}):
        assert req(env, "/api/settings", {"changes": bad})[0] == 400, bad
    s, c = req(env, "/api/connections")
    voice = next(i for i in c["items"] if i["id"] == "voice")
    assert voice["state"] == "ok" and any("stays on this machine" in d for d in voice["detail"])
    env.ctx.settings.tts = {"provider": "container", "base_url": "http://127.0.0.1:9/v1"}
    voice = next(i for i in req(env, "/api/connections")[1]["items"] if i["id"] == "voice")
    assert voice["state"] == "warn" and voice["summary"] == "Not reachable"
    env.ctx.settings.tts = {"provider": "auto"}
    assert next(i for i in req(env, "/api/connections")[1]["items"] if i["id"] == "voice")["state"] == "off"      # nothing set up: optional
    assert any(f["key"] == "tts.speed" and f["group"] == "Voice" for f in config.editable(env.ctx.settings)["fields"])
