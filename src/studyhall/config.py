
from __future__ import annotations

import json
import os
import sys
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__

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
DEFAULT_ORGANIZATION = {"layout": "auto", "categories": {}, "rules": [], "fallback": "Unsorted",
                        "week_detection": "automatic", "week_naming": "Week NN", "folder_style": "keep", "file_style": "keep"}
ORGANIZATION_LAYOUTS = [
    ["auto", "Automatic"],
    ["week_only", "Week only"],
    ["week_category", "Week, then content type"],
    ["category_week", "Content type, then week"],
    ["moodle", "Moodle structure"],
    ["flat", "Flat"],
    ["existing", "Keep existing structure"],
]
NAME_STYLES = [
    ["keep", "Keep as they are"],
    ["title", "Title Case (Lecture Notes 03)"],
    ["lower", "lower case (lecture notes 03)"],
    ["snake", "snake_case (lecture_notes_03)"],
    ["snake_title", "Snake_Title (Lecture_Notes_03)"],
    ["kebab", "kebab-case (lecture-notes-03)"],
    ["pascal", "PascalCase (LectureNotes03)"],
    ["camel", "camelCase (lectureNotes03)"],
]
DEFAULT_FILES = {"group_by": "section", "organize_own": True, "organize_remove_empty": True, "zip_extracted": True, "zip_search_depth": 4}
DEFAULT_SYNC = {"files": True, "deadlines": True, "announcements": True, "submission_status_days": 30, "min_interval_minutes": 15}
HIDE_DEFAULT = ["_moodle_sync", "__pycache__", "node_modules"]


class ConfigError(ValueError):
    pass


def default_home() -> Path:
    if os.environ.get("STUDYHALL_HOME"):
        return Path(os.environ["STUDYHALL_HOME"]).expanduser()
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    new, old = base / "studyhall", base / "moodle-app"
    return old if old.is_dir() and not new.exists() else new


@dataclass
class Settings:
    home: Path
    site_url: str = ""
    site_aliases: dict = field(default_factory=dict)
    dest_root: "Path | None" = None
    exclude_course_ids: set = field(default_factory=set)
    keywords: dict = field(default_factory=dict)
    own_categories: bool = False
    week_folders: dict = field(default_factory=lambda: dict(DEFAULT_WEEK_RULE))
    organization: dict = field(default_factory=lambda: deepcopy(DEFAULT_ORGANIZATION))
    tree_hide: list = field(default_factory=lambda: list(HIDE_DEFAULT))
    files: dict = field(default_factory=lambda: dict(DEFAULT_FILES))
    llm: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)
    chat: dict = field(default_factory=dict)
    tts: dict = field(default_factory=dict)
    addons: dict = field(default_factory=dict)
    sync: dict = field(default_factory=lambda: dict(DEFAULT_SYNC))
    timezone: str = "Europe/Berlin"
    open_on_launch: str = "tab"
    port: int = 8765

    @property
    def db_path(self) -> Path:
        new, old = self.home / "studyhall.db", self.home / "moodle_app.db"
        return old if old.is_file() and not new.exists() else new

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
        if self.own_categories:
            return dict(self.organization.get("categories") or {})
        return {**DEFAULT_CATEGORIES, **self.keywords, **self.organization.get("categories", {})}

    def require_root(self) -> Path:
        if not self.dest_root:
            raise ConfigError('Set "dest_root" (the folder that holds one folder per module) in ' + str(self.config_path))
        if not self.dest_root.is_dir():
            if os.environ.get("STUDYHALL_CONTAINER"):
                raise ConfigError(f"Docker cannot see {self.dest_root}: set STUDY_DIR in .env to it (or a folder above it), or let Docker see your home folder")
            raise ConfigError(f"dest_root does not exist: {self.dest_root}")
        return self.dest_root

    def require_site(self) -> str:
        if not self.site_url:
            raise ConfigError('Set "site_url" in ' + str(self.config_path))
        return self.site_url


MOUNTS = (("/study", "STUDYHALL_STUDY_HOST"), ("/host", "STUDYHALL_HOME_HOST"))


def mounts() -> list:
    if not os.environ.get("STUDYHALL_CONTAINER"):
        return []
    return [(Path(c), Path(os.environ[e])) for c, e in MOUNTS if os.environ.get(e) and Path(c).is_dir()]


def _swap(p: Path, pairs) -> "Path | None":
    for a, b in pairs:
        if p == a or a in p.parents:
            return b / p.relative_to(a)
    return None


def to_container(p: "Path | str") -> Path:
    p = Path(p).expanduser()
    pairs = sorted(((h, c) for c, h in mounts()), key=lambda x: -len(x[0].parts))
    return _swap(p, pairs) or p if pairs and not p.is_dir() else p


def to_host(p: "Path | str") -> Path:
    p = Path(p)
    return _swap(p, mounts()) or p


def load(home: "Path | str | None" = None) -> Settings:
    home = Path(home).expanduser() if home else default_home()
    s = Settings(home=home)
    if os.environ.get("STUDYHALL_STUDY"):
        s.dest_root = Path(os.environ["STUDYHALL_STUDY"]).expanduser()
    p = s.config_path
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ConfigError(f"{p} is not valid JSON: {e}")
        s.site_url = (raw.get("site_url") or "").rstrip("/")
        s.dest_root = to_container(raw["dest_root"]) if raw.get("dest_root") else s.dest_root
        s.exclude_course_ids = {str(x) for x in raw.get("exclude_course_ids", [])}
        s.keywords = raw.get("keywords") or {}
        s.week_folders = {**DEFAULT_WEEK_RULE, **(raw.get("week_folders") or {})}
        s.organization = {**deepcopy(DEFAULT_ORGANIZATION), **(raw.get("organization") or {})}
        s.own_categories = bool((raw.get("organization") or {}).get("categories"))
        s.organization["categories"] = {**s.keywords, **s.organization.get("categories", {})}
        s.tree_hide = raw.get("tree_hide", s.tree_hide)
        s.site_aliases = raw.get("site_aliases") or {}
        s.files = {**DEFAULT_FILES, **(raw.get("files") or {})}
        s.llm = raw.get("llm") or {}
        s.notes = raw.get("notes") or {}
        s.tts = raw.get("tts") or {}
        s.addons = raw.get("addons") or {}
        s.chat = raw.get("chat") or {}
        s.notes.setdefault("prompts_dir", str(home / "prompts"))
        s.sync = {**DEFAULT_SYNC, **(raw.get("sync") or {})}
        s.timezone = raw.get("timezone", s.timezone)
        s.port = int(raw.get("port", s.port))
        s.open_on_launch = str(raw.get("open_on_launch", s.open_on_launch)).lower()
        if s.open_on_launch not in ("tab", "window", "none"):
            s.open_on_launch = "tab"
    return s


def split_args(line: str, windows: "bool | None" = None) -> list:

    import shlex
    windows = os.name == "nt" if windows is None else windows
    if not windows:
        return shlex.split(line or "")
    parts = shlex.split(line or "", posix=False)
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]


def join_args(args, windows: "bool | None" = None) -> str:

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
        return s.token_path.read_text(encoding="utf-8").strip()
    raise ConfigError(f"No Moodle token. Run `studyhall token`, or set MOODLE_TOKEN. (Expected file: {s.token_path})")


def save_token(s: Settings, token: str) -> None:
    write_private(s.token_path, token.strip() + "\n")





PRESETS = [
    ("Weekly lectures and workshops", "Week folders first, then content type; weeks also found from section numbers.",
     {"organization.layout": "week_category", "organization.week_detection": "section_index", "organization.week_naming": "Week NN"}),
    ("Content type first", "Lectures, Workshops, Exams… each with week subfolders.",
     {"organization.layout": "category_week", "organization.week_detection": "automatic"}),
    ("Keep my folders", "New files follow the folders you already have; names stay as they are.",
     {"organization.layout": "existing", "organization.folder_style": "keep", "organization.file_style": "keep"}),
    ("Consistent names", "Title Case folders, snake_case files, Week 03.",
     {"organization.folder_style": "title", "organization.file_style": "snake", "organization.week_naming": "Week NN"}),
    ("Gentle on Moodle", "One download at a time, at most one check an hour.",
     {"sync.parallel_downloads": 1, "sync.min_interval_minutes": 60}),
    ("Fast downloads", "Six downloads at once, check whenever asked.",
     {"sync.parallel_downloads": 6, "sync.min_interval_minutes": 0}),
]

FIELDS = [
    ("dest_root", "Study folder", "path", "Setup", "The folder that holds one folder per module.", {"card": "Moodle and folders"}),
    ("site_url", "Moodle address", "text", "Setup", "Any page of your Moodle, or your university's full name; the app finds the address.", {"restart": True, "card": "Moodle and folders"}),
    ("timezone", "Time zone", "text", "Setup", "Used for deadlines and the calendar, e.g. Europe/Zurich.", {"restart": True, "card": "Moodle and folders"}),
    ("organization.layout", "Default course layout", "choice", "Organization", "Where new downloads go. Automatic follows existing week folders, else category folders.",
     {"options": ORGANIZATION_LAYOUTS, "card": "Layout"}),
    ("organization.week_detection", "Week detection", "choice", "Organization", "Section numbers help when Moodle sections are weeks but are not named Week.",
     {"options": [["automatic", "From names"], ["section_index", "From names and section numbers"], ["off", "Do not detect weeks"]], "card": "Layout"}),
    ("organization.fallback", "Catch-all folder", "text", "Organization", "Files that match no category go here instead of being guessed.", {"card": "Layout"}),
    ("organization.week_naming", "Week folder names", "choice", "Organization", "How new week folders are numbered. Organize can rename existing ones.",
     {"options": [["Week NN", "Week 03"], ["Week N", "Week 3"]], "card": "Names"}),
    ("organization.folder_style", "Folder name style", "choice", "Organization", "For new folders inside module folders. Organize renames existing ones.",
     {"options": NAME_STYLES, "card": "Names"}),
    ("organization.file_style", "File name style", "choice", "Organization", "For new downloads. Organize renames files already downloaded.",
     {"options": NAME_STYLES, "card": "Names"}),
    ("sync.files", "Check for new files", "bool", "Sync and files", "Off: Check Moodle skips files; deadlines and announcements still update.", {"card": "What Check Moodle does"}),
    ("sync.deadlines", "Check deadlines", "bool", "Sync and files", "Assignments, quizzes and calendar events with a due date.", {"card": "What Check Moodle does"}),
    ("sync.announcements", "Check announcements", "bool", "Sync and files", "Posts in each course's announcements forum.", {"card": "What Check Moodle does"}),
    ("sync.min_interval_minutes", "Wait between checks (minutes)", "int", "Sync and files", "Pressing Check Moodle sooner does nothing. 0 always checks.",
     {"min": 0, "max": 1440, "card": "What Check Moodle does"}),
    ("sync.submission_status_days", "Submission status: days ahead", "int", "Sync and files", "Deadlines further ahead are not asked whether you submitted.",
     {"min": 0, "max": 365, "card": "What Check Moodle does", "advanced": True}),
    ("exclude_course_ids", "Courses to ignore", "list", "Sync and files", "Moodle course ids, one per line. Easier: stop following a course under Setup.",
     {"card": "What Check Moodle does", "advanced": True}),
    ("sync.parallel_downloads", "Downloads at the same time", "int", "Sync and files", "More is faster on a good connection; 1 is gentlest on Moodle.",
     {"min": 1, "max": 8, "card": "Downloads"}),
    ("week_folders.threshold", "Week subfolders from", "int", "Sync and files", "Automatic layout: a category gets week subfolders once a week has this many files.",
     {"min": 1, "max": 50, "card": "Downloads"}),
    ("week_folders.categories", "Categories with week subfolders", "list", "Sync and files", "Automatic layout only, one per line, e.g. Lectures.",
     {"card": "Downloads", "advanced": True}),
    ("files.group_by", "Group Moodle files by", "choice", "Sync and files", "How the Moodle pane in Files groups each course. Display only; folders do not change.",
     {"options": [["section", "Moodle section (its own name)"], ["week", "Week number"]], "card": "Files page"}),
    ("files.organize_own", "Organize includes your own files", "bool", "Sync and files", "Off: Organize moves only files that came from Moodle.",
     {"card": "Files page"}),
    ("files.organize_remove_empty", "Organize removes emptied folders", "bool", "Sync and files", "Folders left empty by an Organize plan are removed; Undo brings them back.",
     {"card": "Files page"}),
    ("files.zip_extracted", "Unpacked zips count as downloaded", "bool", "Sync and files", "A Moodle .zip whose folder of the same name exists shows as Extracted.",
     {"card": "Files page"}),
    ("files.zip_search_depth", "Folder levels searched for unpacked zips", "int", "Sync and files", "How deep below the course folder to look for that folder.",
     {"min": 0, "max": 10, "card": "Files page", "advanced": True}),
    ("tree_hide", "Folders hidden in Files", "list", "Sync and files", "One name per line. Folders starting with a dot are always hidden.", {"card": "Files page"}),
    ("llm.stop_at", "Stop at this share of your plan limit", "float", "AI and audio", "0.8 stops AI jobs at 80% of your 5-hour or weekly Claude limit.",
     {"min": 0.05, "max": 1, "card": "Usage"}),
    ("notes.max_input_tokens", "Course text per request (tokens)", "int", "AI and audio", "About 4 characters each. Less is cheaper; more reads longer files whole.",
     {"min": 2000, "max": 400000, "card": "Usage", "advanced": True}),
    ("llm.executable", "Claude command", "text", "AI and audio", "Full path to claude, only if it is not found on its own.", {"card": "Usage", "advanced": True}),
    ("llm.key_env", "API key variable", "text", "AI and audio", "Environment variable that holds your key, if not ANTHROPIC_API_KEY or OPENAI_API_KEY.",
     {"card": "Usage", "advanced": True}),
    ("notes.output_dir", "Notes folder name", "text", "AI and audio", "Created inside each module folder for generated notes and guides.", {"card": "Notes"}),
    ("notes.group", "Notes are written", "choice", "AI and audio", "Default for the AI page; you can change it per run.",
     {"options": [["week", "Per week"], ["term", "Per category (whole term)"]], "card": "Notes"}),
    ("notes.format", "Notes format", "choice", "AI and audio", "Applies to notes and study guides. LaTeX can be compiled in Study when pdflatex exists.",
     {"options": [["markdown", "Markdown"], ["latex", "LaTeX (.tex)"]], "card": "Notes"}),
    ("notes.pages.mode", "Slides without readable text", "choice", "AI and audio", "Describing sends page images to the Slide images model, after you confirm.",
     {"options": [["off", "Skip them"], ["auto", "Describe them from a page image"]], "card": "Notes"}),
    ("notes.prompts_dir", "Prompt templates folder", "path", "AI and audio", "Your edited prompts live here; the AI page's Prompts button edits them.",
     {"card": "Notes", "advanced": True}),
    ("chat.engine", "Chat engine", "choice", "AI and audio", "Claude Code reads and searches the project folder itself. Model chat sees only attached files.",
     {"options": [["auto", "Claude Code if found, else Model chat"], ["claude_code", "Claude Code"], ["model", "Model chat"]], "card": "Chat"}),
    ("tts.provider", "Voice engine", "choice", "AI and audio", "Auto tries the voice server, then the built-in engine.",
     {"options": [["auto", "Auto"], ["container", "Voice server (Kokoro)"], ["inprocess", "In this app (`[audio]` extra)"], ["design", "Voice-design server"]], "card": "Voice"}),
    ("addons.voice_autostart", "Start the Kokoro add-on when needed", "bool", "AI and audio", "Runs the voice server installed in Settings › Add-ons while audio is made.",
     {"card": "Voice"}),
    ("tts.voice", "Voice", "text", "AI and audio", "e.g. af_heart; pick from the list when the server answers. Voice-design: a preset or description.", {"card": "Voice"}),
    ("tts.speed", "Speed", "float", "AI and audio", "1.0 is normal; 0.5 to 2.0.", {"min": 0.5, "max": 2.0, "card": "Voice"}),
    ("tts.lang", "Language", "choice", "AI and audio", "The audio script is written in this language.",
     {"options": [[k, v] for k, v in (("en", "English"), ("es", "Spanish"), ("fr", "French"), ("hi", "Hindi"), ("it", "Italian"), ("ja", "Japanese"), ("pt", "Portuguese"), ("zh", "Chinese"))], "card": "Voice"}),
    ("tts.minutes", "Audio guide length (minutes)", "int", "AI and audio", "Target length of one audio guide.", {"min": 1, "max": 60, "card": "Voice"}),
    ("tts.format", "Audio file", "choice", "AI and audio", "MP3 is about a tenth of the size of WAV.", {"options": [["mp3", "MP3"], ["wav", "WAV"]], "card": "Voice"}),
    ("tts.base_url", "Voice server address", "text", "AI and audio", "e.g. http://kokoro:8880/v1 in Docker. Empty uses $TTS_BASE_URL.", {"card": "Voice", "advanced": True}),
    ("tts.model", "Voice server model", "text", "AI and audio", "Model name the voice server expects. Empty uses kokoro.", {"card": "Voice", "advanced": True}),
    ("tts.local", "Voice server runs on this computer", "bool", "AI and audio", "Tick if it is local but its address does not show it; confirms then say so.",
     {"card": "Voice", "advanced": True}),
    ("tts.design_url", "Voice-design server address", "text", "AI and audio", "Only for the Voice-design engine. Empty uses $TTS_DESIGN_URL.", {"card": "Voice", "advanced": True}),
    ("tts.design_model", "Voice-design model", "text", "AI and audio", "Only for the Voice-design engine. Empty uses its default model.", {"card": "Voice", "advanced": True}),
    ("tts.design_seed", "Voice-design seed", "int", "AI and audio", "Same seed, same voice for a description. Empty picks a new one each time.",
     {"min": 0, "max": 2147483647, "optional": True, "card": "Voice", "advanced": True}),
    ("open_on_launch", "When the app starts", "choice", "Startup", "What the start script or studyhall serve opens.",
     {"options": [["tab", "Open in a new tab"], ["window", "Open in a new window"], ["none", "Open nothing"]], "card": "Startup"}),
    ("port", "Port", "int", "Startup", "The app's local address uses it, e.g. 127.0.0.1:8765. Docker uses PORT in .env.",
     {"min": 1024, "max": 65535, "restart": True, "card": "Startup"}),
]


TASK_LABELS = {"notes": "Notes", "guide": "Study guide", "audio_script": "Audio script", "chat": "Chat", "ask": "Ask", "vision": "Slide images"}
PROVIDER_OPTIONS = [["claude_cli", "Claude command (signed-in)"], ["claude", "Anthropic API key"],
                    ["openai_compat", "OpenAI-compatible server"], ["cli", "Any command"]]


def model_scopes():

    return [("llm", None, "Default")] + [(f"llm.tasks.{t}", t, label) for t, label in TASK_LABELS.items()]


for _scope, _task, _label in model_scopes():
    _first = [["", "Auto"], ["auto", "Auto (explicit)"]] if _task is None else [["", "Default"], ["auto", "Auto"]]
    FIELDS += [
        (f"{_scope}.provider", f"{_label}: provider", "choice", "AI and audio", "", {"options": _first + PROVIDER_OPTIONS, "table": True}),
        (f"{_scope}.model", f"{_label}: model", "text", "AI and audio", "", {"table": True}),
        (f"{_scope}.base_url", f"{_label}: server address", "text", "AI and audio", "", {"table": True}),
        (f"{_scope}.command", f"{_label}: command", "args", "AI and audio", "", {"table": True}),
        (f"{_scope}.local", f"{_label}: runs on this computer", "bool", "AI and audio", "", {"table": True}),
        (f"{_scope}.timeout", f"{_label}: time limit (seconds)", "int", "AI and audio", "", {"table": True, "optional": True, "min": 10, "max": 7200}),
        (f"{_scope}.thinking", f"{_label}: thinking", "tribool", "AI and audio", "", {"table": True}),
        (f"{_scope}.cap_output", f"{_label}: cap answer length", "tribool", "AI and audio", "", {"table": True}),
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
            "week_folders.threshold": DEFAULT_WEEK_RULE["threshold"], "week_folders.categories": DEFAULT_WEEK_RULE["categories"],
            "notes.max_input_tokens": 24000, "tree_hide": HIDE_DEFAULT, "files.group_by": "section", "files.organize_own": True, "files.organize_remove_empty": True, "files.zip_extracted": True, "files.zip_search_depth": 4, "llm.stop_at": 0.8,
            "organization.layout": "auto", "organization.fallback": DEFAULT_ORGANIZATION["fallback"],
            "organization.week_detection": "automatic", "organization.week_naming": "Week NN",
            "organization.folder_style": "keep", "organization.file_style": "keep",
            "notes.output_dir": "Notes", "notes.group": "week", "notes.format": "markdown", "notes.pages.mode": "off", "chat.engine": "auto",
            "tts.provider": "auto", "tts.model": "kokoro", "tts.format": "mp3", "tts.voice": "af_heart", "tts.speed": 1.0, "tts.lang": "en", "tts.minutes": 10}


def editable(s: Settings) -> dict:
    raw = _raw(s)
    out = []
    hints = {"notes.prompts_dir": str(s.home / "prompts"), "llm.executable": "found automatically", "llm.key_env": "ANTHROPIC_API_KEY",
             "tts.base_url": "$TTS_BASE_URL", "tts.model": "kokoro"}
    for key, label, kind, group, help_, extra in FIELDS:
        empty = [] if kind in ("list", "args") else False if kind == "bool" else ""
        v = _get(raw, key, DEFAULTS.get(key, empty))
        if kind == "tribool":
            v = "on" if v is True else "off" if v is False else ""
        if key == "dest_root" and not v and os.environ.get("STUDYHALL_STUDY"):
            v = os.environ["STUDYHALL_STUDY"]
        if key == "dest_root" and v:
            host = _swap(Path(v), mounts())
            v = str(host) if host else v
        out.append({"key": key, "label": label, "kind": kind, "group": group, "help": help_, "value": v, "table": bool(extra.get("table")),
                    "options": extra.get("options"), "min": extra.get("min"), "max": extra.get("max"), "restart": bool(extra.get("restart")),
                    "card": extra.get("card") or group, "advanced": bool(extra.get("advanced")), "placeholder": hints.get(key, "")})
    presets = [{"name": n, "help": d, "changes": c} for n, d, c in PRESETS]
    return {"fields": out, "presets": presets, "config_path": str(s.config_path), "home": str(s.home), "version": __version__}


def _clean(key, kind, extra, v):
    if kind == "tribool":
        if v in ("", None):
            return None
        if v in ("on", True):
            return True
        if v in ("off", False):
            return False
        raise ValueError(f"{_FIELD[key][1]}: default, on or off")
    if kind in ("int", "float") and extra.get("optional") and v in ("", None):
        return None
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
    if kind == "args":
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
        if v and not to_container(v).is_dir():
            if os.environ.get("STUDYHALL_CONTAINER"):
                raise ValueError("Study folder: Docker cannot see that folder. Set STUDY_DIR in .env to it (or a folder above it), "
                                 "or let Docker see your home folder, then run `docker compose up -d`")
            raise ValueError("Study folder: that folder does not exist")
    elif key == "notes.output_dir":
        if not v or "/" in v or v.startswith("."):
            raise ValueError("Notes folder name: a plain folder name")
    elif key == "organization.fallback":
        if not v or "/" in v or "\\" in v or v.startswith("."):
            raise ValueError("Catch-all folder: a plain folder name")
    elif key.endswith(".base_url"):
        v = v.rstrip("/")
        if v and not v.startswith(("http://", "https://")):
            raise ValueError(f"{_FIELD[key][1]}: must start with http:// or https://")
    return v


def _check_models(raw):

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
        if key == "dest_root" and clean:
            clean = str(to_host(clean))
        if clean is None or (kind != "tribool" and (key in ("dest_root", "site_url", "tts.base_url", "tts.design_url", "tts.design_model",
                                                           "llm.executable", "llm.key_env", "notes.prompts_dir") or extra.get("table")) and clean in ("", [], False)):
            _unset(raw, key)
        else:
            _set(raw, key, clean)
        if extra.get("restart"):
            restart.append(key)
    if any(_FIELD[k][5].get("table") for k in changes):
        errors += _check_models(raw)
        tasks = _get(raw, "llm.tasks")
        if isinstance(tasks, dict):
            raw["llm"]["tasks"] = {t: v for t, v in tasks.items() if v != {}}
            if not raw["llm"]["tasks"]:
                del raw["llm"]["tasks"]
    if errors:
        raise ValueError("; ".join(errors))
    write_private(s.config_path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    fresh = load(s.home)
    live = {k: getattr(fresh, k) for k in ("exclude_course_ids", "week_folders", "organization", "tree_hide", "files", "llm", "notes", "sync", "open_on_launch", "tts", "chat", "addons")}
    for k, val in live.items():
        setattr(s, k, val)
    s.site_url, s.dest_root, s.timezone = fresh.site_url, fresh.dest_root, fresh.timezone
    if changes.get("llm.provider") == "claude" and not s.llm.get("key_file"):
        raw = _raw(s)
        _set(raw, "llm.key_file", ".llm_key")
        write_private(s.config_path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
        s.llm = load(s.home).llm
    return restart


def save_organization(s: Settings, categories: dict, rules: list) -> None:
    raw = _raw(s)
    org = raw.get("organization") or {}
    org["categories"] = categories
    org["rules"] = rules
    raw["organization"] = org
    write_private(s.config_path, json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    fresh = load(s.home)
    s.organization, s.keywords, s.own_categories = fresh.organization, fresh.keywords, fresh.own_categories


def _unset(d, dotted):
    parts = dotted.split(".")
    for part in parts[:-1]:
        d = d.get(part)
        if not isinstance(d, dict):
            return
    d.pop(parts[-1], None)


def ensure_defaults(s: Settings) -> None:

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
