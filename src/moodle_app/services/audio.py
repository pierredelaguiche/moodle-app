"""Audio guides, in two visible steps (docs/ARCHITECTURE.md, "The AI layer").

1. **Script** (LLM, task `audio_script`): a note, a study guide or any text file is rewritten for listening and saved as
   `<module>/Notes/Audio/<name> - script.md`. It is editable and protected by the notes manifest like a note: an edited script is
   never overwritten without *Rewrite*. A long source is rewritten section by section; there is no merge step.
2. **Speech** (a local TTS engine, `tts/providers.py`): the script is split by paragraph, each piece is spoken, and the pieces are
   joined into `<module>/Notes/Audio/<name>.mp3` (or `.wav`). Pieces are kept in `<home>/cache/tts` until the job succeeds, so a
   cancelled or failed run resumes where it stopped.

Both run as jobs (queued, cancellable between sections / pieces, progress through `ctx.progress` and `ctx.detail`). The time to speak is
estimated from a speed factor measured on this computer (`Test voice`, and every finished piece), kept per engine in the database.
Script text goes only to the engine named in `tts.base_url` (`Engine.where` says whether that is this computer)."""
from __future__ import annotations

import base64
import re
import shutil
import time
from pathlib import Path
from types import SimpleNamespace

from ..llm.providers import LLMError, LLMLimit, estimate_tokens
from ..notes import planner, prompts
from ..notes.extract import SOURCE_SUFFIXES, extract_info, split_text
from ..tts import providers as tts

SCRIPT_SUFFIX = " - script.md"
AUDIO_SUFFIXES = (".mp3", ".wav", ".m4a")
VERSION = "audio_script_v1"
SPEECH_VERSION = "audio_speech_v1"
FACTOR_KEY = "tts_factor"
DEFAULT_FACTOR = 0.35                        # seconds to make one second of audio, until one has been measured
SYSTEM = ("You turn study material into a script that is read aloud by a text-to-speech voice. Use only the supplied text; "
          "explain more than the page does, but add no new facts. Everything you write is spoken, so write maths, symbols and "
          "abbreviations as words. Output only the script.")
SAMPLE = {"en": "This is a test of the voice.", "es": "Hola, esta es una prueba de la voz.", "fr": "Bonjour, ceci est un test de la voix.",
          "it": "Ciao, questa è una prova della voce.", "pt": "Olá, este é um teste da voz.", "hi": "नमस्ते, यह आवाज़ का परीक्षण है।",
          "ja": "こんにちは、これは音声のテストです。", "zh": "你好，这是语音测试。"}
MINUTES = (1, 60)


def minutes_text(seconds):
    """`3 min` / `45 s`: the one way durations are written to the person."""
    return f"{round(seconds / 60)} min" if seconds >= 90 else f"{max(1, round(seconds))} s"


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class Audio:
    """Audio guides for one `AI` (it supplies the providers, the lock, the study folder and the usage chip)."""

    def __init__(self, ai):
        self.ai, self.x = ai, ai.x

    # ---------- settings
    def cfg(self, **over):
        """The `tts` config with its defaults; `over` replaces keys for one call (a preview of unsaved choices)."""
        t = {**(self.x.settings.tts or {}), **{k: v for k, v in over.items() if v not in (None, "")}}
        speed = min(2.0, max(0.5, float(t.get("speed") or 1.0)))
        minutes = min(MINUTES[1], max(MINUTES[0], int(t.get("minutes") or 10)))
        return {**t, "voice": t.get("voice") or "af_heart", "speed": round(speed, 2), "lang": t.get("lang") or "en", "minutes": minutes,
                "max_chunk": int(t.get("max_chunk") or 1500), "part_chars": int(t.get("part_chars") or 12000)}

    def engine(self, **over):
        return tts.make_engine({**self.cfg(**over)})

    def factor(self, engine):
        """(seconds to make one second of audio, whether it was measured) for this engine."""
        with self.ai.lock:
            f = (self.x.settings_repo.get(FACTOR_KEY, {}) or {}).get(engine.key)
        if f:
            return float(f["factor"]), True
        return float(self.cfg().get("speed_factor") or DEFAULT_FACTOR), False

    def learn(self, engine, audio_s, gen_s):
        """A running average of how long this engine takes per second of audio (the last 20 measurements count)."""
        if audio_s <= 0.5 or gen_s <= 0:
            return
        new = gen_s / audio_s
        with self.ai.lock, self.x.conn:
            allf = self.x.settings_repo.get(FACTOR_KEY, {}) or {}
            old = allf.get(engine.key) or {"factor": new, "n": 0}
            n = min(old["n"] + 1, 20)
            allf[engine.key] = {"factor": round(old["factor"] + (new - old["factor"]) / n, 4), "n": n}
            self.x.settings_repo.set(FACTOR_KEY, allf)

    # ---------- where things are
    def _where(self, rel):
        """(module, source path, is_script, script rel, output stem) for a file inside a module."""
        f = self.ai._inside(rel)
        root = self.ai._root()
        module = next((m for m in sorted(self.ai.modules(), key=len, reverse=True) if (root / m) in f.parents), None)
        if not module or not f.is_file():
            raise ValueError("pick a note or text file inside a module")
        out = self.x.settings.notes.get("output_dir", "Notes")
        is_script = f.name.endswith(SCRIPT_SUFFIX)
        stem = f.name[:-len(SCRIPT_SUFFIX)] if is_script else f.stem
        base = f"{module}/{out}/Audio/"
        return module, f, is_script, f"{base}{stem}{SCRIPT_SUFFIX}", base + stem

    @staticmethod
    def _body(f):
        """The text of a source: Markdown and text are read as they are (front matter dropped), PDFs go through the text cache."""
        if f.suffix.lower() in (".md", ".markdown", ".txt"):
            return planner.strip_front_matter(f.read_text(encoding="utf-8", errors="replace")).strip()
        if f.suffix.lower() not in SOURCE_SUFFIXES:
            raise ValueError(f"{f.name} is not a note, a PDF or a text file")
        return extract_info(f)[0].strip()

    def _status(self, out, rel, version, input_hash, force):
        """new / kept (yours) / overwrite / refresh / fresh: the notes rule, so an edited script or file is never replaced unasked."""
        with self.ai.lock:
            man = self.x.notes_manifest.all()
        return planner._decide(SimpleNamespace(out=out, version=version), input_hash, man, rel, force)

    # ---------- planning (no model, no engine call except a quick voice list)
    def plan(self, rel, minutes=None, force=False):
        """What *Audio guide* would do for `rel`, as data for the confirm: the script step (model, tokens, status) and the
        speech step (engine, where the text goes, audio length, time to make it). Calls no model and speaks nothing."""
        module, f, is_script, script_rel, stem = self._where(rel)
        c = self.cfg(minutes=minutes)
        script_f = self.ai._root() / script_rel
        out = {"module": module, "script_rel": script_rel, "minutes": c["minutes"], "voice": c["voice"], "speed": c["speed"], "lang": c["lang"]}
        if is_script:                                           # speak an edited script: nothing to write first
            script = {"runs": False, "status": "fresh", "note": "script already written"}
        else:
            text = self._body(f)
            if not text:
                raise ValueError("there is no text in this file")
            parts = self.parts(text, c)
            ih = planner.sha(VERSION + "\0" + text + f"\0{c['minutes']}\0{c['lang']}")
            st = self._status(script_f, script_rel, VERSION, ih, force)
            out_chars = c["minutes"] * 1000
            overhead = estimate_tokens(prompts.DEFAULTS["audio_script"][1]) + 300
            script = {"status": st, "runs": st in ("new", "refresh", "overwrite"), "parts": len(parts), "chars": len(text),
                      "in_tokens": estimate_tokens(text) + overhead * len(parts), "out_tokens": out_chars // 3 + 200 * len(parts),
                      "note": {"kept": "edited by you: kept (tick Rewrite to replace it)", "fresh": "script is up to date"}.get(st, "")}
            try:
                p = self.ai.provider("audio_script")
                script["target"] = self.ai.describe(p, "audio_script")
                script["limit_problem"] = p.limit_problem()
            except LLMError as e:
                script["error"] = str(e)
        out["script"] = script
        # the speech step is planned from the script when it exists, else from the planned length (minutes of speech)
        chars = len(self._body(script_f)) if script_f.is_file() else c["minutes"] * 1000
        speech = {"chars": chars, "pieces": max(1, len(tts.chunk_script(self._body(script_f), c["max_chunk"]))) if script_f.is_file() else None}
        try:
            eng = self.engine()
            fac, measured = self.factor(eng)
            audio_s = tts.estimate_seconds(chars, c["speed"])
            gen_s = audio_s * fac
            audio_rel = f"{stem}.{eng.fmt}"
            ih = planner.sha(SPEECH_VERSION + "\0" + "|".join([eng.key, eng.fmt, c["voice"], str(c["speed"]), c["lang"]]))      # + the script text, below
            st = "new"
            if script_f.is_file():
                ih = planner.sha(ih + "\0" + self._body(script_f))
                st = self._status(self.ai._root() / audio_rel, audio_rel, SPEECH_VERSION, ih, force)
            speech.update(ok=True, audio_rel=audio_rel, status=st, runs=st in ("new", "refresh", "overwrite"), audio_s=audio_s, gen_s=gen_s, measured=measured,
                          text=f"~{minutes_text(audio_s)} of audio, ready in about {minutes_text(gen_s)} on this computer"
                          + ("" if measured else " (estimate improves after the first piece)"),
                          target={"engine": eng.name, "to": eng.destination, "where": eng.where, "local": not eng.remote, "fmt": eng.fmt,
                                  "voice": c["voice"], "speed": c["speed"]})
        except tts.TTSError as e:
            speech.update(ok=False, error=str(e), runs=False)
        out["speech"] = speech
        out["audio_rel"] = speech.get("audio_rel")
        return out

    def parts(self, text, c):
        """The source cut into requests of at most `part_chars`, at headings first: a long source is rewritten section by section."""
        sections = [s for s in re.split(r"(?m)^(?=#{1,3}\s)", text) if s.strip()]
        parts, cur = [], ""
        for s in sections:
            for piece in split_text(s, c["part_chars"]):
                if cur and len(cur) + len(piece) > c["part_chars"]:
                    parts.append(cur)
                    cur = ""
                cur += piece if not cur else "\n\n" + piece
        if cur:
            parts.append(cur)
        return parts or [text]

    # ---------- step 1: the script
    def script_job(self, rel, minutes=None, force=False):
        """The job body that writes the script for `rel` (a note, a study guide or any text file). Returns a function for `App.start`."""
        module, f, is_script, script_rel, _ = self._where(rel)
        if is_script:
            raise ValueError("this already is a script: use Make audio")
        c = self.cfg(minutes=minutes)
        text = self._body(f)
        if not text:
            raise ValueError("there is no text in this file")
        source_rel = f.relative_to(self.ai._root()).as_posix()
        out = self.ai._root() / script_rel
        ih = planner.sha(VERSION + "\0" + text + f"\0{c['minutes']}\0{c['lang']}")
        status = self._status(out, script_rel, VERSION, ih, force)
        if status == "kept":
            raise ValueError("The script was edited by you and is kept. Tick Rewrite to replace it (the old one is kept as .bak).")
        provider = self.ai.provider("audio_script", cached=not force)
        _, tpl = prompts.get("audio_script", self.ai._pdir())
        parts = self.parts(text, c)
        language = tts.LANG_NAMES.get(c["lang"], "English")

        def work():
            if status == "fresh" and not force:
                print(f"{script_rel}: up to date")
                return
            if provider.limit_problem():
                raise LLMLimit(provider.limit_problem())
            total_chars, goal, tin, tout, texts = max(1, sum(map(len, parts))), c["minutes"] * 1000, 0, 0, []
            print(f"Writing the script for {f.name}: {len(parts)} part(s), about {c['minutes']} min. Model: {provider.destination}")
            for i, part in enumerate(parts, 1):
                self.x.check()
                self.x.progress(i - 1, len(parts))
                chars = max(300, round(goal * len(part) / total_chars))
                note = ("Begin with one sentence saying what this script covers. " if i == 1 else "Continue directly: no greeting, no introduction. ") \
                    + ("End with a short recap of the main points." if i == len(parts) else "This is not the last part: do not conclude or recap; stop where the text stops.")
                prompt = prompts.render(tpl, module=module.split("/")[-1], title=f.stem, part=f"(part {i} of {len(parts)})" if len(parts) > 1 else "",
                                        language=language, chars=chars, closing=note, text=part)
                res = provider.complete(SYSTEM, prompt, min(8000, chars // 2 + 600))
                if res.truncated:
                    print(f"  ! part {i} was cut off by the model's output limit; raise the minutes or shorten the source")
                tin += res.input_tokens or estimate_tokens(prompt)
                tout += res.output_tokens or estimate_tokens(res.text)
                texts.append(planner.strip_fences(res.text).strip())
                print(f"  part {i}/{len(parts)} done")
            self.x.progress(len(parts), len(parts))
            body = "\n\n".join(texts) + "\n"
            head = ("---\n" f"module: {module.split('/')[-1]}\nsource: {source_rel}\n" f"generated_by: moodle-app audio ({VERSION})\nmodel: {provider.model}\n"
                    f"language: {c['lang']}\nminutes: {c['minutes']}\ngenerated: {time.strftime('%Y-%m-%d')}\n---\n\n")
            if out.exists() and (status == "overwrite" or force):
                shutil.copy2(out, out.with_name(out.name + ".bak"))
                print(f"  previous script kept as {out.name}.bak")
            planner.atomic_write(out, head + body)
            with self.ai.lock, self.x.conn:
                self.x.notes_manifest.put(script_rel, ih, VERSION, planner.file_hash(out), time.strftime("%Y-%m-%dT%H:%M:%S"))
            self.ai._save(provider.limits)
            print(f"Script written: {script_rel} ({len(body):,} characters, about {minutes_text(tts.estimate_seconds(len(body)))} of speech; {tin:,} tokens in, {tout:,} out)")
        return work

    # ---------- step 2: the speech
    def speak_job(self, rel, force=False, **over):
        """The job body that speaks a script (`rel` may be the script, or the note it came from) into one audio file."""
        module, f, is_script, script_rel, stem = self._where(rel)
        script_f = f if is_script else self.ai._root() / script_rel
        if not script_f.is_file():
            raise ValueError("write the script first")
        c = self.cfg(**over)
        eng = self.engine(**over)
        text = self._body(script_f)
        pieces = tts.chunk_script(text, c["max_chunk"])
        if not pieces:
            raise ValueError("the script has no text to speak")
        audio_rel = f"{stem}.{eng.fmt}"
        out = self.ai._root() / audio_rel
        ih = planner.sha(planner.sha(SPEECH_VERSION + "\0" + "|".join([eng.key, eng.fmt, c["voice"], str(c["speed"]), c["lang"]])) + "\0" + text)
        status = self._status(out, audio_rel, SPEECH_VERSION, ih, force)
        if status == "kept":
            raise ValueError(f"{Path(audio_rel).name} exists and was not made by this app. Tick Rewrite to replace it.")
        cache = self.x.settings.home / "cache" / "tts"
        label = f"{c['voice']} x{c['speed']}"

        def work():
            if status == "fresh" and not force:
                print(f"{audio_rel}: up to date")
                return
            cache.mkdir(parents=True, exist_ok=True)
            fac, _ = self.factor(eng)
            total_chars = sum(map(len, pieces))
            made_s = spent = fresh_audio = 0.0
            datas, files = [], []
            print(f"Speaking {len(pieces)} piece(s) with {eng.destination}, voice {label}")
            for n, piece in enumerate(pieces, 1):
                self.x.check()
                key = planner.sha("|".join([eng.key, eng.fmt, c["voice"], str(c["speed"]), c["lang"], piece]))[:32]
                pf = cache / f"{key}.{eng.fmt}"
                files.append(pf)
                if pf.is_file() and pf.stat().st_size:
                    data, took = pf.read_bytes(), 0.0                       # done in an earlier, interrupted run
                else:
                    data, took = tts.timed(eng.speak, piece, c["voice"], c["speed"], c["lang"])
                    tmp = pf.with_name(pf.name + ".tmp")
                    tmp.write_bytes(data)
                    tmp.replace(pf)
                secs = eng.seconds(data, len(piece), c["speed"])
                datas.append(data)
                made_s += secs
                if took:
                    spent, fresh_audio = spent + took, fresh_audio + secs
                rate = spent / fresh_audio if fresh_audio else fac           # measured here, else the stored factor
                left_chars = total_chars - sum(map(len, pieces[:n]))
                eta = tts.estimate_seconds(left_chars, c["speed"]) * rate
                self.x.progress(n, len(pieces))
                self.x.detail(f"{clock(made_s)} of audio" + (f" · about {minutes_text(eta)} left" if n < len(pieces) else ""))
            audio = tts.join(datas, eng.fmt)
            out.parent.mkdir(parents=True, exist_ok=True)
            if out.exists() and (status == "overwrite" or force):
                shutil.copy2(out, out.with_name(out.name + ".bak"))
            tmp = out.with_name(out.name + ".tmp")
            tmp.write_bytes(audio)
            tmp.replace(out)
            with self.ai.lock, self.x.conn:
                self.x.notes_manifest.put(audio_rel, ih, SPEECH_VERSION, planner.file_hash(out), time.strftime("%Y-%m-%dT%H:%M:%S"))
            self.learn(eng, fresh_audio, spent)
            for pf in set(files):                                        # the pieces were only for resuming
                pf.unlink(missing_ok=True)
            print(f"Audio written: {audio_rel} ({minutes_text(made_s)}, {len(audio) // 1024:,} KB)")
        return work

    # ---------- the voice: state, test and preview
    def state(self):
        """What the voice settings and the *Make audio* controls need: the engine (or why there is none), the grouped voices, the choices."""
        c = self.cfg()
        out = {"voice": c["voice"], "speed": c["speed"], "lang": c["lang"], "minutes": c["minutes"], "langs": tts.LANG_NAMES}
        try:
            eng = self.engine()
        except tts.TTSError as e:
            return {**out, "ok": False, "error": str(e), "voices": []}
        try:
            names = eng.voices()
        except tts.TTSError:
            names = []
        fac, measured = self.factor(eng)
        return {**out, "ok": True, "engine": eng.name, "to": eng.destination, "where": eng.where, "local": not eng.remote, "fmt": eng.fmt,
                "voices": tts.group_voices(names), "factor": fac, "measured": measured}

    def check(self, preview=False, voice=None, speed=None, lang=None):
        """*Test voice*: speak one sentence, measure the engine's speed and remember it. With `preview` the sentence comes back as
        audio (base64) for the page to play; nothing is saved to the study folder."""
        c = self.cfg(voice=voice, speed=speed, lang=lang)
        eng = self.engine(voice=voice, speed=speed, lang=lang)
        text = SAMPLE.get(c["lang"], SAMPLE["en"])
        data, took = tts.timed(eng.speak, text, c["voice"], c["speed"], c["lang"])
        secs = eng.seconds(data, len(text), c["speed"])
        self.learn(eng, secs, took)
        fac, measured = self.factor(eng)
        out = {"ok": True, "engine": eng.name, "to": eng.destination, "where": eng.where, "voice": c["voice"], "speed": c["speed"], "fmt": eng.fmt,
               "audio_seconds": round(secs, 2), "took_seconds": round(took, 2), "factor": fac, "measured": measured,
               "lines": tts.diagnose(self.cfg())}
        if preview:
            out["audio"] = base64.b64encode(data).decode("ascii")
        return out
