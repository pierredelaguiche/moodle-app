"""Text-to-speech engines (standard library only unless you install the `[audio]` extra). The only module that speaks.

  ContainerEngine   POST <base_url>/audio/speech (OpenAI-style), e.g. Kokoro-FastAPI in the compose `voice` profile; any compatible server works
  InProcessEngine   the `kokoro` package in this process (`pip install ".[audio]"`; pulls in PyTorch, needs espeak-ng); 24 kHz WAV
  DesignEngine      an OpenAI-style server whose voice is a text description (Qwen3-TTS VoiceDesign via mlx-audio); `tts.provider: design`, never chosen by `auto`

`make_engine(cfg)` chooses in order (`tts.provider: auto`): the container's address (config `tts.base_url`, else $TTS_BASE_URL), then the
in-process engine, else it raises TTSError("Voice: not set up ..."). Engines return bytes of one audio format (`engine.fmt`: mp3 or wav);
`join()` puts the pieces of a long script together. Text only goes to the address in `tts.base_url`, and `where` says whether that is this computer.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import wave
from urllib.parse import urlparse


class TTSError(RuntimeError):
    pass


LANGS = {"a": ("en", "English", "American"), "b": ("en", "English", "British"), "e": ("es", "Spanish", "Spanish"),
         "f": ("fr", "French", "French"), "h": ("hi", "Hindi", "Hindi"), "i": ("it", "Italian", "Italian"),
         "j": ("ja", "Japanese", "Japanese"), "p": ("pt", "Portuguese", "Portuguese"), "z": ("zh", "Chinese", "Chinese")}
LANG_NAMES = {"en": "English", "es": "Spanish", "fr": "French", "hi": "Hindi", "it": "Italian", "ja": "Japanese", "pt": "Portuguese", "zh": "Chinese"}
# Kokoro v1.0 voices, bundled with the in-process engine (the container lists its own: GET /audio/voices)
BUNDLED_VOICES = ["af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
                  "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx", "am_puck", "am_santa",
                  "bf_alice", "bf_emma", "bf_isabella", "bf_lily", "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
                  "ef_dora", "em_alex", "em_santa", "ff_siwis", "hf_alpha", "hf_beta", "hm_omega", "hm_psi", "if_sara", "im_nicola",
                  "jf_alpha", "jf_gongitsune", "jf_nezumi", "jf_tebukuro", "jm_kumo", "pf_dora", "pm_alex", "pm_santa",
                  "zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi", "zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang"]
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "host.docker.internal")


def voice_group(voice):
    """(language code, language, accent) of a Kokoro voice name such as `bf_emma`; unknown names are grouped as 'Other'."""
    code, lang, accent = LANGS.get((voice or "")[:1], ("", "Other", "Other"))
    return code, lang, accent


def group_voices(names):
    """[{lang, accent, code, voices: [name]}] ordered with English first, for the grouped list in Settings."""
    groups = {}
    for n in sorted(set(names)):
        code, lang, accent = voice_group(n)
        groups.setdefault((lang, accent), {"lang": lang, "accent": accent, "code": code, "voices": []})["voices"].append(n)
    return sorted(groups.values(), key=lambda g: (g["lang"] != "English", g["lang"], g["accent"]))


def chunk_script(text, limit=1500):
    """Split a script into pieces of at most `limit` characters, at paragraph breaks; a paragraph over the limit is cut at
    sentence ends, and a sentence over it at a space. Markdown markers are dropped: a piece is what the engine says aloud."""
    pieces = []
    for para in re.split(r"\n\s*\n", text or ""):
        para = re.sub(r"\s+", " ", re.sub(r"(?m)^\s{0,3}(#{1,6}|[-*+>])\s+", "", para)).strip()
        if not para:
            continue
        while len(para) > limit:
            cut = max((m.end() for m in re.finditer(r"[.!?。！？]\s", para[:limit])), default=0) or para.rfind(" ", 0, limit) + 1 or limit
            pieces.append(para[:cut].strip())
            para = para[cut:].strip()
        if para:
            pieces.append(para)
    return pieces


def wav_seconds(data):
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError):
        return 0.0


def join(pieces, fmt):
    """The audio of every piece as one file. WAV pieces are joined with `wave` (same format required); MP3 frames stand alone,
    so pieces are concatenated after dropping the ID3 tag a later piece may carry."""
    if not pieces:
        raise TTSError("nothing to join")
    if fmt == "wav":
        out, params = io.BytesIO(), None
        with wave.open(out, "wb") as w:
            for p in pieces:
                with wave.open(io.BytesIO(p)) as r:
                    if params is None:
                        params = r.getparams()
                        w.setparams(params)
                    elif r.getparams()[:3] != params[:3]:
                        raise TTSError("pieces have different audio formats")
                    w.writeframes(r.readframes(r.getnframes()))
        return out.getvalue()

    def bare(b, first):
        if not first and b[:3] == b"ID3" and len(b) > 10:
            n = ((b[6] & 0x7F) << 21) | ((b[7] & 0x7F) << 14) | ((b[8] & 0x7F) << 7) | (b[9] & 0x7F)
            return b[10 + n:]
        return b
    return b"".join(bare(p, i == 0) for i, p in enumerate(pieces))


def estimate_seconds(chars, speed=1.0):
    """About 1,000 characters of speech per minute at speed 1.0."""
    return chars / 1000.0 * 60.0 / max(float(speed or 1.0), 0.1)


class Engine:
    """What every engine offers. `fmt` is what `speak` returns; `remote` False means the text stays on this computer."""
    name, fmt, remote, who, address = "base", "mp3", False, "", ""

    @property
    def where(self):
        return f"sent to {self.who or self.address}" if self.remote else "stays on this computer"

    @property
    def key(self):
        """Names the engine for the speed factor kept per engine."""
        return f"{self.name}:{self.address}"

    @property
    def destination(self):
        return f"{self.name} ({self.address}), {self.fmt}" + ("" if self.remote else " [local, text stays on this machine]")

    def speak(self, text, voice, speed=1.0, lang="en"):
        raise NotImplementedError

    def voices(self):
        raise NotImplementedError

    def seconds(self, data, chars, speed):
        """Length of what `speak` returned: exact for WAV, an estimate from the text for MP3 (its frames are not parsed)."""
        return wav_seconds(data) if self.fmt == "wav" else estimate_seconds(chars, speed)


class ContainerEngine(Engine):
    """An OpenAI-style speech server: POST <base>/audio/speech {model, input, voice, response_format, speed} -> audio bytes."""
    name = "container"

    def __init__(self, base_url, model="kokoro", fmt="mp3", api_key="", local=None, timeout=600):
        if not base_url:
            raise TTSError("No voice server address (tts.base_url or $TTS_BASE_URL).")
        self.base_url, self.model, self.api_key, self.timeout = base_url.rstrip("/"), model or "kokoro", api_key, timeout
        self.fmt = fmt if fmt in ("mp3", "wav") else "mp3"
        self.address = urlparse(self.base_url).netloc or self.base_url
        host = urlparse(self.base_url).hostname or ""
        # a bare name ("kokoro") is a compose service on this computer's own network; set tts.local to say otherwise
        self.remote = (("." in host or ":" in host) and host not in LOCAL_HOSTS) if local is None else not local
        self.who = host

    def _open(self, req, timeout):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise TTSError(f"HTTP {e.code} from {self.address}: {e.read().decode('utf-8', 'replace')[:200]}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise TTSError(f"could not reach {self.address}: {e}")

    def _headers(self):
        return {"content-type": "application/json", **({"authorization": f"Bearer {self.api_key}"} if self.api_key else {})}

    def speak(self, text, voice, speed=1.0, lang="en"):
        body = json.dumps({"model": self.model, "input": text, "voice": voice, "response_format": self.fmt, "speed": float(speed)}).encode()
        data = self._open(urllib.request.Request(f"{self.base_url}/audio/speech", data=body, headers=self._headers(), method="POST"), self.timeout)
        if not data:
            raise TTSError("the voice server returned no audio")
        return data

    def voices(self, timeout=5):
        raw = self._open(urllib.request.Request(f"{self.base_url}/audio/voices", headers=self._headers()), timeout)
        try:
            v = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise TTSError("unexpected answer from /audio/voices")
        names = v.get("voices", v) if isinstance(v, dict) else v
        return [str(x.get("id") or x.get("name")) if isinstance(x, dict) else str(x) for x in names]


DESIGN_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16"
DESIGN_PRESETS = {
    "narrator": "A calm, clear adult narrator with a warm mid-range voice, a steady pace and a neutral English accent.",
    "lecturer": "A friendly university lecturer, confident and expressive, a moderate pace, a slightly lower pitch.",
    "bright": "A bright, energetic young voice with clear articulation: upbeat, but not rushed.",
}
KOKORO_NAME = re.compile(r"^[a-z]{2}_[a-z0-9]+$")


class DesignEngine(ContainerEngine):
    """A voice-design speech server (OpenAI-style, e.g. `mlx_audio.server` with a Qwen3-TTS VoiceDesign model). The voice is not a
    fixed name but a text description, sent in the `instruct` field (`tts.design_field` renames it):

        POST <base>/audio/speech {model, input, response_format, speed, instruct[, seed]} -> audio bytes

    `voice` is a preset name (`DESIGN_PRESETS`, extended by `tts.presets`) or a free description. A Kokoro-style name such as `af_heart`
    (the app's default voice) means the first preset. The same description is sent with every piece, so the voice may drift between
    pieces on some models; `tts.design_seed` is sent as `seed` when set, for servers that honour it. Not part of `auto`: choose it with
    `tts.provider: design`."""
    name = "design"

    def __init__(self, base_url, model=DESIGN_MODEL, fmt="wav", api_key="", local=None, timeout=900, presets=None, field="instruct", seed=None):
        if not base_url:
            raise TTSError("No voice-design server address (tts.design_url or $TTS_DESIGN_URL).")
        super().__init__(base_url, model or DESIGN_MODEL, fmt, api_key, local, timeout)
        extra = {str(k): str(v).strip() for k, v in (presets if isinstance(presets, dict) else {}).items() if str(v).strip()}
        self.presets = {**DESIGN_PRESETS, **extra}
        self.field = field or "instruct"
        self.seed = seed if isinstance(seed, int) and not isinstance(seed, bool) else None

    @property
    def key(self):
        """Includes the model and the presets, so changing a description makes new audio instead of reusing the old."""
        h = hashlib.sha1(json.dumps(self.presets, sort_keys=True).encode()).hexdigest()[:8]
        return f"{self.name}:{self.address}:{self.model}:{h}"

    def describe(self, voice):
        """The description sent for `voice`: a preset's text, the first preset for empty or Kokoro-style names, else the text itself."""
        v = (voice or "").strip()
        if v in self.presets:
            return self.presets[v]
        if not v or KOKORO_NAME.match(v):
            return next(iter(self.presets.values()))
        return v

    def speak(self, text, voice, speed=1.0, lang="en"):
        body = {"model": self.model, "input": text, "response_format": self.fmt, "speed": float(speed), self.field: self.describe(voice)}
        if self.seed is not None:
            body["seed"] = self.seed
        data = self._open(urllib.request.Request(f"{self.base_url}/audio/speech", data=json.dumps(body).encode(), headers=self._headers(), method="POST"), self.timeout)
        if not data:
            raise TTSError("the voice server returned no audio")
        if (self.fmt == "wav") != (data[:4] == b"RIFF"):
            raise TTSError(f"the server answered with {'WAV' if data[:4] == b'RIFF' else 'non-WAV'} audio but Audio file is {self.fmt.upper()}; "
                           f"set Audio file to {'WAV' if data[:4] == b'RIFF' else 'MP3'}")
        return data

    def voices(self, timeout=5):
        return list(self.presets)


def in_process_available():
    """None when the `[audio]` extra can run, else a sentence saying what is missing."""
    import importlib.util
    missing = [m for m in ("kokoro", "soundfile") if importlib.util.find_spec(m) is None]
    return f"missing Python package(s): {', '.join(missing)} (pip install \".[audio]\")" if missing else None


class InProcessEngine(Engine):
    """Kokoro in this process (optional extra). 24 kHz WAV; MP3 only when `ffmpeg` exists and mp3 is asked for."""
    name, address, remote = "in-process", "kokoro", False

    def __init__(self, fmt="wav"):
        why = in_process_available()
        if why:
            raise TTSError(why)
        self.ffmpeg = shutil.which("ffmpeg")
        self.fmt = "mp3" if fmt == "mp3" and self.ffmpeg else "wav"
        self._pipes = {}

    def _pipe(self, code):
        if code not in self._pipes:
            from kokoro import KPipeline
            self._pipes[code] = KPipeline(lang_code=code)
        return self._pipes[code]

    def speak(self, text, voice, speed=1.0, lang="en"):
        import numpy as np
        import soundfile
        code = (voice or "a")[:1] if (voice or "")[1:2] in ("f", "m") else "a"
        chunks = [np.asarray(audio) for _, _, audio in self._pipe(code)(text, voice=voice, speed=float(speed)) if audio is not None]
        if not chunks:
            raise TTSError("the engine produced no audio")
        buf = io.BytesIO()
        soundfile.write(buf, np.concatenate(chunks), 24000, format="WAV", subtype="PCM_16")
        data = buf.getvalue()
        if self.fmt != "mp3":
            return data
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([self.ffmpeg, "-loglevel", "error", "-i", "pipe:0", "-f", "mp3", "pipe:1"], input=data, capture_output=True, cwd=d, timeout=300)
        if p.returncode or not p.stdout:
            raise TTSError("ffmpeg could not make mp3: " + p.stderr.decode("utf-8", "replace")[:200])
        return p.stdout

    def voices(self):
        return list(BUNDLED_VOICES)


def _probe(engine):
    try:
        return engine.voices(timeout=2)
    except TTSError:
        return None


def make_engine(cfg, env=None):
    """The engine `tts` config asks for. provider: auto (container, then in-process), container, inprocess.
    Raises TTSError('Voice: not set up ...') when nothing can speak."""
    cfg, env = cfg or {}, env if env is not None else os.environ
    kind = cfg.get("provider") or "auto"
    url = cfg.get("base_url") or env.get("TTS_BASE_URL", "")
    fmt = cfg.get("format") or "mp3"
    local = cfg.get("local") if isinstance(cfg.get("local"), bool) else None

    def container():
        return ContainerEngine(url, cfg.get("model") or "kokoro", fmt, env.get("TTS_API_KEY", ""), local)
    if kind == "container":
        return container()
    if kind == "inprocess":
        return InProcessEngine(fmt)
    if kind == "design":
        return DesignEngine(cfg.get("design_url") or env.get("TTS_DESIGN_URL", ""), cfg.get("design_model") or DESIGN_MODEL, cfg.get("format") or "wav",
                            env.get("TTS_API_KEY", ""), local, presets=cfg.get("presets"), field=cfg.get("design_field"), seed=cfg.get("design_seed"))
    if kind != "auto":
        raise TTSError(f'Unknown voice provider "{kind}". Use auto, container, inprocess or design.')
    notes = []
    if url:
        e = container()
        if _probe(e) is not None:
            return e
        notes.append(f"nothing answers at {e.address}")
    else:
        notes.append("no voice server address (tts.base_url or $TTS_BASE_URL)")
    why = in_process_available()
    if not why:
        return InProcessEngine(fmt)
    notes.append("in-process: " + why)
    raise TTSError("Voice: not set up (" + "; ".join(notes) + "). Start it with `docker compose --profile voice up -d`, or install the [audio] extra.")


def diagnose(cfg, env=None):
    """Lines saying what the voice set-up finds, for Settings and `Test voice`."""
    cfg, env = cfg or {}, env if env is not None else os.environ
    url = cfg.get("base_url") or env.get("TTS_BASE_URL", "")
    lines = [f"voice server: {url or 'none set'}"]
    if url:
        try:
            lines.append(f"  answers: {len(ContainerEngine(url, local=cfg.get('local') if isinstance(cfg.get('local'), bool) else None).voices(timeout=2))} voices")
        except TTSError as e:
            lines.append(f"  not reachable: {e}")
    durl = cfg.get("design_url") or env.get("TTS_DESIGN_URL", "")
    if durl or cfg.get("provider") == "design":
        lines.append(f"voice-design server: {durl or 'none set'} (model {cfg.get('design_model') or DESIGN_MODEL})")
    why = in_process_available()
    lines.append("in-process engine: " + ("ready" if not why else why))
    return lines


def timed(fn, *a):
    """(result, seconds) of one call, for the speed factor."""
    t = time.monotonic()
    out = fn(*a)
    return out, time.monotonic() - t
