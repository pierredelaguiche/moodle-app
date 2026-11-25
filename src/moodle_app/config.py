"""Settings and the data directory.

Everything the app owns lives in one directory (override with MOODLE_APP_HOME):
    config.json        what you edit (site, study folder, keywords, llm, notes)
    token              the Moodle token (mode 0600)
    .llm_key           optional LLM key file (mode 0600)
    moodle_app.db      SQLite: everything the app learns (files, deadlines, announcements, history, notes manifest)
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CATEGORIES = {
    ".":          ["handbook", "module guide", "module descriptor"],
    "Exams":      ["exam", "exams", "mock", "past paper", "past papers"],
    "Ethics":     ["ethics", "ethical", "consent", "information sheet", "participant"],
    "Workshops":  ["workshop", "lab", "practical", "tutorial", "seminar", "exercise", "worksheet", "problem sheet"],
    "Coursework": ["coursework", "assignment", "assessment", "dissertation", "proposal", "specification", "specs", "cw"],
    "Lectures":   ["lecture", "slides", "lec"],
    "Examples":   ["past project", "previous project", "example project", "exemplar", "past dissertation"],
}
DEFAULT_WEEK_RULE = {"threshold": 3, "categories": ["Workshops", "Lectures"]}
DEFAULT_SYNC = {"files": True, "deadlines": True, "announcements": True, "submission_status_days": 30, "min_interval_minutes": 15}
HIDE_DEFAULT = ["_moodle_sync", "__pycache__", "node_modules"]


class ConfigError(ValueError):
    pass


def default_home() -> Path:
    if os.environ.get("MOODLE_APP_HOME"):
        return Path(os.environ["MOODLE_APP_HOME"]).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "moodle-app"
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "moodle-app"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "moodle-app"


@dataclass
class Settings:
    home: Path
    site_url: str = ""
    dest_root: "Path | None" = None
    exclude_course_ids: set = field(default_factory=set)
    keywords: dict = field(default_factory=dict)
    week_folders: dict = field(default_factory=lambda: dict(DEFAULT_WEEK_RULE))
    tree_hide: list = field(default_factory=lambda: list(HIDE_DEFAULT))
    llm: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)
    chat: dict = field(default_factory=dict)         # the Chat page: `engine` (auto | claude_code | model)
    tts: dict = field(default_factory=dict)          # the voice: engine address, voice, speed, language, minutes (see tts/providers.py)
    sync: dict = field(default_factory=lambda: dict(DEFAULT_SYNC))
    timezone: str = "Europe/Berlin"
    open_on_launch: str = "tab"            # tab | window | none (none: just print the address, for a bookmark)
    port: int = 8765                       # the web app's fixed port, so its address can be bookmarked

    @property
    def db_path(self) -> Path:
        return self.home / "moodle_app.db"

    @property
    def web_token_path(self) -> Path:
        return self.home / "web_token"

    @property
    def config_path(self) -> Path:
        return self.home / "config.json"

    @property
    def token_path(self) -> Path:
        return self.home / "token"

    @property
    def categories(self) -> dict:
        return {**DEFAULT_CATEGORIES, **self.keywords}

    def require_root(self) -> Path:
        if not self.dest_root:
            raise ConfigError('Set "dest_root" (the folder that holds one folder per module) in ' + str(self.config_path))
        if not self.dest_root.is_dir():
            raise ConfigError(f"dest_root does not exist: {self.dest_root}")
        return self.dest_root

    def require_site(self) -> str:
        if not self.site_url:
            raise ConfigError('Set "site_url" in ' + str(self.config_path))
        return self.site_url


def load(home: "Path | str | None" = None) -> Settings:
    home = Path(home).expanduser() if home else default_home()
    s = Settings(home=home)
    if os.environ.get("MOODLE_APP_STUDY"):                  # the container's mounted study folder; a folder chosen in Settings wins
        s.dest_root = Path(os.environ["MOODLE_APP_STUDY"]).expanduser()
    p = s.config_path
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ConfigError(f"{p} is not valid JSON: {e}")
        s.site_url = (raw.get("site_url") or "").rstrip("/")
        s.dest_root = Path(raw["dest_root"]).expanduser() if raw.get("dest_root") else s.dest_root
        s.exclude_course_ids = {str(x) for x in raw.get("exclude_course_ids", [])}
        s.keywords = raw.get("keywords") or {}
        s.week_folders = {**DEFAULT_WEEK_RULE, **(raw.get("week_folders") or {})}
        s.tree_hide = raw.get("tree_hide", s.tree_hide)
        s.llm = raw.get("llm") or {}
        s.notes = raw.get("notes") or {}
        s.tts = raw.get("tts") or {}
        s.chat = raw.get("chat") or {}
        s.notes.setdefault("prompts_dir", str(home / "prompts"))          # edit prompts on the AI page; overrides live here
        s.sync = {**DEFAULT_SYNC, **(raw.get("sync") or {})}
        s.timezone = raw.get("timezone", s.timezone)
        s.port = int(raw.get("port", s.port))
        s.open_on_launch = str(raw.get("open_on_launch", s.open_on_launch)).lower()
        if s.open_on_launch not in ("tab", "window", "none"):
            s.open_on_launch = "tab"
    return s


def split_args(line: str, windows: "bool | None" = None) -> list:
    """A command typed as one line -> its arguments. No shell is involved; this only decides where arguments end.

    Quotes group words on every system. A backslash escapes the next character on macOS and Linux, but on Windows it is
    an ordinary character, so `C:\\Tools\\llm.exe -m {model}` keeps its path. Raises ValueError for an unclosed quote."""
    import shlex
    windows = os.name == "nt" if windows is None else windows
    if not windows:
        return shlex.split(line or "")
    parts = shlex.split(line or "", posix=False)                # keeps backslashes, and the quotes around a quoted argument
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]


def join_args(args, windows: "bool | None" = None) -> str:
    """The inverse of `split_args`: one line that reads back as the same arguments. Only arguments that need quotes get them."""
    import re
    import shlex
    windows = os.name == "nt" if windows is None else windows
    plain = re.compile(r"[\w@%+=:,./{}\\-]+" if windows else r"[\w@%+=:,./{}-]+")
    return " ".join(a if plain.fullmatch(a) else (f'"{a}"' if windows else shlex.quote(a)) for a in map(str, args or []))


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def read_token(s: Settings) -> str:
    tok = os.environ.get("MOODLE_TOKEN")
    if tok:
        return tok.strip()
    if s.token_path.exists():
        return s.token_path.read_text().strip()
    raise ConfigError(f"No Moodle token. Run `moodle-app token`, or set MOODLE_TOKEN. (Expected file: {s.token_path})")


def save_token(s: Settings, token: str) -> None:
    write_private(s.token_path, token.strip() + "\n")


# ---------------------------------------------------------------- settings editable from the app
# (key, label, kind, group, help, extra).  Keys are dotted paths into config.json; kinds: text path bool int float choice list args
# extra: options / min / max / restart (True = takes effect the next time the app starts) / table (shown as the model table, not in a group)
FIELDS = [
    ("open_on_launch", "When the app starts", "choice", "Launch", "Where the page opens. 'Nothing' only prints the address, for a bookmark.",
     {"options": [["tab", "Open in a new tab"], ["window", "Open in a new window"], ["none", "Open nothing"]]}),
    ("port", "Port", "int", "Launch", "Keeps the address the same, so you can bookmark it.", {"min": 1024, "max": 65535, "restart": True}),
    ("dest_root", "Study folder", "path", "Folders", "The folder that holds one folder per module.", {"restart": True}),
    ("site_url", "Moodle address", "text", "Folders", "For example https://moodle.example.ac.uk", {"restart": True}),
    ("timezone", "Time zone", "text", "Folders", "For example Europe/Zurich. Used for deadlines and the calendar.", {"restart": True}),
    ("exclude_course_ids", "Courses to ignore", "list", "Sync", "Moodle course ids, one per line or comma-separated.", {}),
    ("sync.files", "Download files", "bool", "Sync", "", {}),
    ("sync.deadlines", "Check deadlines", "bool", "Sync", "", {}),
    ("sync.announcements", "Check announcements", "bool", "Sync", "", {}),
    ("sync.min_interval_minutes", "Minimum minutes between syncs", "int", "Sync", "Clicking Sync sooner than this does nothing.", {"min": 0, "max": 1440}),
    ("sync.parallel_downloads", "Files downloaded at the same time", "int", "Sync", "1 downloads one after the other.", {"min": 1, "max": 8}),
    ("sync.submission_status_days", "Submission status: days ahead", "int", "Sync", "How far ahead deadlines get their submission status checked.", {"min": 0, "max": 365}),
    ("week_folders.threshold", "Split into week folders from", "int", "Files", "A category with at least this many files gets week folders.", {"min": 1, "max": 50}),
    ("tree_hide", "Hide in Files", "list", "Files", "Folder names the Files page does not show. Names starting with a dot are always hidden.", {}),
    ("llm.stop_at", "Stop at this share of your plan limit", "float", "AI", "0.8 = stop when 80% of the 5-hour or weekly limit is used.", {"min": 0.05, "max": 1}),
    ("chat.engine", "Chat engine", "choice", "AI", "Claude Code works in your folders; Model chat answers from files you add, with any model.",
     {"options": [["auto", "Claude Code if found, else Model chat"], ["claude_code", "Claude Code"], ["model", "Model chat"]]}),
    ("notes.output_dir", "Notes folder name", "text", "AI", "Created inside each module.", {}),
    ("notes.group", "Notes are written", "choice", "AI", "What the AI page and `notes` start with; both can choose per run.",
     {"options": [["week", "Per week"], ["term", "Per category (whole term)"]]}),
    ("notes.pages.mode", "Slides without readable text", "choice", "AI", "Auto: describe such pages with the Slide images model (Settings > Connections) before the notes are written. Asks before sending.",
     {"options": [["off", "Skip them"], ["auto", "Describe them from a page image"]]}),
    ("tts.provider", "Engine", "choice", "Voice", "Audio guides: the speech server first (auto), then the in-process engine (`[audio]` extra).",
     {"options": [["auto", "Auto"], ["container", "Voice server"], ["inprocess", "In this app (`[audio]` extra)"], ["design", "Voice-design server"]]}),
    ("tts.base_url", "Voice server address", "text", "Voice", "Kokoro-FastAPI in Docker: http://kokoro:8880/v1. Empty uses $TTS_BASE_URL.", {}),
    ("tts.design_url", "Voice-design server address", "text", "Voice", "Engine: Voice-design server. e.g. mlx_audio.server on this Mac: http://host.docker.internal:8000/v1. Empty uses $TTS_DESIGN_URL.", {}),
    ("tts.design_model", "Voice-design model", "text", "Voice", "Sent as `model`. Empty: mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16.", {}),
    ("tts.model", "Voice model", "text", "Voice", "Sent to the server as `model`.", {}),
    ("tts.format", "Audio file", "choice", "Voice", "MP3 is about a tenth the size of WAV.", {"options": [["mp3", "MP3"], ["wav", "WAV"]]}),
    ("tts.local", "Server runs on this computer", "bool", "Voice", "Turn on when the address cannot say (a name with dots).", {}),
    ("tts.voice", "Voice", "text", "Voice", "A voice name such as af_heart or bf_emma; the voice card lists them. With the voice-design engine: a preset (narrator, lecturer, bright) or a description of the voice.", {}),
    ("tts.speed", "Speed", "float", "Voice", "0.5 to 2.0.", {"min": 0.5, "max": 2.0}),
    ("tts.lang", "Language", "choice", "Voice", "The script is written in this language.",
     {"options": [[k, v] for k, v in (("en", "English"), ("es", "Spanish"), ("fr", "French"), ("hi", "Hindi"), ("it", "Italian"), ("ja", "Japanese"), ("pt", "Portuguese"), ("zh", "Chinese"))]}),
    ("tts.minutes", "Audio guide length (minutes)", "int", "Voice", "About 1,000 characters of script per minute.", {"min": 1, "max": 60}),
]

# ---------------------------------------------------------------- a model per task (Settings > Connections > AI model)
# The same five fields for the default ("llm") and for every task ("llm.tasks.<task>"). They are validated like the
# fields above but shown as one table, not as an option group (extra["table"]).
TASK_LABELS = {"notes": "Notes", "guide": "Study guide", "audio_script": "Audio script", "chat": "Chat", "ask": "Ask", "vision": "Slide images"}
PROVIDER_OPTIONS = [["claude_cli", "Claude command (signed-in)"], ["claude", "Anthropic API key"],
                    ["openai_compat", "OpenAI-compatible server"], ["cli", "Any command"]]


def model_scopes():
    """[(config path, task or None, label)]: the default first, then one per task."""
    return [("llm", None, "Default")] + [(f"llm.tasks.{t}", t, label) for t, label in TASK_LABELS.items()]


for _scope, _task, _label in model_scopes():
    _first = [["", "Auto"], ["auto", "Auto (explicit)"]] if _task is None else [["", "Default"], ["auto", "Auto"]]
    FIELDS += [
        (f"{_scope}.provider", f"{_label}: provider", "choice", "Models", "", {"options": _first + PROVIDER_OPTIONS, "table": True}),
        (f"{_scope}.model", f"{_label}: model", "text", "Models", "", {"table": True}),
        (f"{_scope}.base_url", f"{_label}: server address", "text", "Models", "", {"table": True}),
        (f"{_scope}.command", f"{_label}: command", "args", "Models", "", {"table": True}),
        (f"{_scope}.local", f"{_label}: runs on this computer", "bool", "Models", "", {"table": True}),
    ]
_FIELD = {f[0]: f for f in FIELDS}


def _get(d, dotted, default=None):
    for part in dotted.split("."):
        if not isinstance(d, dict) or part not in d:
            return default
        d = d[part]
    return d


def _set(d, dotted, value):
    parts = dotted.split(".")
    for part in parts[:-1]:
        if not isinstance(d.get(part), dict):
            d[part] = {}
        d = d[part]
    d[parts[-1]] = value


def _raw(s: Settings) -> dict:
    if not s.config_path.exists():
        return {}
    try:
        raw = json.loads(s.config_path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ConfigError(f"{s.config_path} is not valid JSON: {e}")
    return raw if isinstance(raw, dict) else {}


DEFAULTS = {"open_on_launch": "tab", "port": 8765, "timezone": "Europe/Berlin", "sync.files": True, "sync.deadlines": True,
            "sync.announcements": True, "sync.min_interval_minutes": 15, "sync.parallel_downloads": 4, "sync.submission_status_days": 30,
            "week_folders.threshold": DEFAULT_WEEK_RULE["threshold"], "tree_hide": HIDE_DEFAULT, "llm.stop_at": 0.8, "notes.output_dir": "Notes", "notes.group": "week", "notes.pages.mode": "off", "chat.engine": "auto",
            "tts.provider": "auto", "tts.model": "kokoro", "tts.format": "mp3", "tts.voice": "af_heart", "tts.speed": 1.0, "tts.lang": "en", "tts.minutes": 10}


def editable(s: Settings) -> dict:
    """What the Settings page shows: every field with its current value (file value, else the default in use)."""
    raw = _raw(s)
    out = []
    for key, label, kind, group, help_, extra in FIELDS:
        v = _get(raw, key, DEFAULTS.get(key, [] if kind in ("list", "args") else False if kind == "bool" else ""))
        if key == "dest_root" and not v and os.environ.get("MOODLE_APP_STUDY"):
            v = os.environ["MOODLE_APP_STUDY"]                  # what the app uses: the container's study folder
        out.append({"key": key, "label": label, "kind": kind, "group": group, "help": help_, "value": v, "table": bool(extra.get("table")),
                    "options": extra.get("options"), "min": extra.get("min"), "max": extra.get("max"), "restart": bool(extra.get("restart"))})
    return {"fields": out, "config_path": str(s.config_path), "home": str(s.home)}


def _clean(key, kind, extra, v):
    if kind == "bool":
        if not isinstance(v, bool):
            raise ValueError(f"{_FIELD[key][1]}: yes or no")
        return v
    if kind in ("int", "float"):
        try:
            n = int(v) if kind == "int" and float(v) == int(float(v)) else float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{_FIELD[key][1]}: needs a number")
        if (extra.get("min") is not None and n < extra["min"]) or (extra.get("max") is not None and n > extra["max"]):
            raise ValueError(f"{_FIELD[key][1]}: between {extra.get('min')} and {extra.get('max')}")
        return round(n, 2) if kind == "float" else n
    if kind == "choice":
        if v not in [o[0] for o in extra["options"]]:
            raise ValueError(f"{_FIELD[key][1]}: not one of the choices")
        return v
    if kind == "list":
        items = v if isinstance(v, list) else str(v or "").replace(",", "\n").splitlines()
        return [str(x).strip() for x in items if str(x).strip()]
    if kind == "args":                              # a command: a list of arguments, or one line split like a shell would (never run by one)
        if isinstance(v, list):
            return [str(x) for x in v if str(x) != ""]
        try:
            return split_args(str(v or ""))
        except ValueError as e:
            raise ValueError(f"{_FIELD[key][1]}: {e}")
    v = str(v or "").strip()
    if key == "site_url":
        v = v.rstrip("/")
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("Moodle address: must start with https://")
    elif key == "timezone":
        from zoneinfo import ZoneInfo
        try:
            ZoneInfo(v)
        except Exception:
            raise ValueError("Time zone: not a known name (try Europe/Zurich)")
    elif key == "dest_root":
        if v and not Path(v).expanduser().is_dir():
            if os.environ.get("MOODLE_APP_CONTAINER"):          # a Mac/Windows path typed into the Docker version
                raise ValueError("Study folder: the app runs in Docker and sees your study folder as /study. To use another folder, "
                                 "set STUDY_DIR in .env to it and run `docker compose up -d`")
            raise ValueError("Study folder: that folder does not exist")
    elif key == "notes.output_dir":
        if not v or "/" in v or v.startswith("."):
            raise ValueError("Notes folder name: a plain folder name")
    elif key.endswith(".base_url"):
        v = v.rstrip("/")
        if v and not v.startswith(("http://", "https://")):
            raise ValueError(f"{_FIELD[key][1]}: must start with http:// or https://")
    return v


def _check_models(raw):
    """A model row must be usable as a whole: a server needs an address and a model, a command needs a command.
    Checked on the merged file, so a half-filled row is refused instead of failing later, mid-job."""
    errors = []
    for scope, _, label in model_scopes():
        row = _get(raw, scope, {}) or {}
        kind = row.get("provider")
        if kind == "openai_compat" and not (row.get("base_url") and row.get("model")):
            errors.append(f"{label}: an OpenAI-compatible server needs an address and a model")
        elif kind == "cli" and not row.get("command"):
            errors.append(f"{label}: give the command to run")
    return errors


def update(s: Settings, changes: dict) -> list:
    """Validate, merge into config.json (other keys are kept as they are), reload `s` in place. Returns the keys that need a restart."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("nothing to save")
    unknown = [k for k in changes if k not in _FIELD]
    if unknown:
        raise ValueError("not a setting: " + ", ".join(unknown))
    raw = _raw(s)
    errors, restart = [], []
    for key, v in changes.items():
        _, _, kind, _, _, extra = _FIELD[key]
        try:
            clean = _clean(key, kind, extra, v)
        except ValueError as e:
            errors.append(str(e))
            continue
        if (key in ("dest_root", "site_url", "tts.base_url", "tts.design_url", "tts.design_model") or extra.get("table")) and clean in ("", [], False):
            _unset(raw, key)                       # empty = back to the default
        else:
            _set(raw, key, clean)
        if extra.get("restart"):
            restart.append(key)
    if any(_FIELD[k][5].get("table") for k in changes):
        errors += _check_models(raw)
        tasks = _get(raw, "llm.tasks")
        if isinstance(tasks, dict):                # a task set back to the default leaves no empty entry behind
            raw["llm"]["tasks"] = {t: v for t, v in tasks.items() if v != {}}
            if not raw["llm"]["tasks"]:
                del raw["llm"]["tasks"]
    if errors:
        raise ValueError("; ".join(errors))
    write_private(s.config_path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    fresh = load(s.home)
    live = {k: getattr(fresh, k) for k in ("exclude_course_ids", "week_folders", "tree_hide", "llm", "notes", "sync", "open_on_launch", "tts", "chat")}
    for k, val in live.items():
        setattr(s, k, val)
    s.site_url, s.dest_root, s.timezone = fresh.site_url, fresh.dest_root, fresh.timezone
    if changes.get("llm.provider") == "claude" and not s.llm.get("key_file"):          # an API key saved from the app lives in the data folder
        raw = _raw(s)
        _set(raw, "llm.key_file", ".llm_key")
        write_private(s.config_path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
        s.llm = load(s.home).llm
    return restart


def _unset(d, dotted):
    parts = dotted.split(".")
    for part in parts[:-1]:
        d = d.get(part)
        if not isinstance(d, dict):
            return
    d.pop(parts[-1], None)


def ensure_defaults(s: Settings) -> None:
    """Make the launch options visible in an existing config.json (added once, never changed afterwards)."""
    if not s.config_path.exists():
        return
    try:
        raw = _raw(s)
    except ConfigError:
        return
    missing = {k: v for k, v in (("open_on_launch", s.open_on_launch), ("port", s.port)) if k not in raw}
    if missing:
        raw.update(missing)
        write_private(s.config_path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
