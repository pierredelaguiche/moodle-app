"""Slides whose text is missing or garbled: find them, render them to a picture, have the `vision` model describe them.

Extraction (`extract.py`) gives one `<!-- p.N -->` marker per page. A page is *weak* when it has no text (`p.N: no text (image
only)`), very little, or text that is mostly symbols (a diagram, a scanned slide, a broken font). With `notes.pages.mode`
"auto" those pages are rendered with pymupdf and described by the model of task `vision`; the description is put where the
page's text would be, so the notes model reads it like any other page and cites it as (p.N).

Nothing is sent from here on its own: `describe_pages` is called by the notes run after the plan was shown (and confirmed:
a run with pages to describe always asks). Descriptions are kept in `<home>/cache/pages/`, one file per PDF version, so a
page is described once; remove that folder to describe again with another model.
"""
import hashlib
import json
import re
from pathlib import Path

from .extract import _PAGE_RE, PAGE_MARK, _open_pdf
from ..llm.providers import LLMError

DEFAULTS = {
    "mode": "off",          # off | auto
    "min_chars": 40,        # a page with fewer letters and digits than this counts as weak
    "max_pages": 30,        # most pages described per file in one run (a scanned book is not meant for this)
    "dpi": 110,             # render resolution; 110 keeps a slide readable at about 1,000 px wide
    "max_side": 1600,       # longest side of the picture sent, in pixels
    "max_tokens": 700,      # longest description
}
MARK = "[Slide image, described by the vision model]"
SYSTEM = ("You read one lecture slide shown as a picture, for a student's study notes. Describe only what is visible: the title, "
          "all text, formulas as LaTeX between dollar signs, each diagram or plot (axes, labels, shapes, arrows and what they "
          "mean), and tables. Do not add facts that are not on the slide. If the picture is blank or unreadable, say so in one line.")
PROMPT = "This is page {page} of the slide deck \"{name}\". Describe it for study notes. Be exact and concise."

_PAGE_SPLIT = re.compile(r"(?m)^(<!-- p\.(\d+)(?::[^>]*)? -->)$")
_cache_dir = None


def settings(notes_cfg):
    """`notes.pages` over its defaults."""
    return {**DEFAULTS, **((notes_cfg or {}).get("pages") or {})}


def enabled(notes_cfg):
    return settings(notes_cfg).get("mode") == "auto"


def configure_cache(directory):
    """The folder descriptions are kept in (the app's data folder, never your study folder)."""
    global _cache_dir
    _cache_dir = Path(directory) if directory else None


def split_pages(text):
    """[(page number, marker line, body)] for page-marked text; text before the first marker is ignored (there is none for PDFs)."""
    parts = _PAGE_SPLIT.split(text)
    return [(int(parts[i + 1]), parts[i], parts[i + 2]) for i in range(1, len(parts) - 2, 3)]


def _garbled(body):
    """Mostly symbols or one-letter lines: what a diagram or a broken font extracts to."""
    chars = [c for c in body if not c.isspace()]
    if not chars:
        return False
    if sum(c.isalnum() for c in chars) / len(chars) < 0.5:
        return True
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    return len(lines) >= 8 and sum(len(ln) <= 2 for ln in lines) / len(lines) > 0.6


def weak_pages(text, min_chars=DEFAULTS["min_chars"]):
    """[(page, reason)] for pages worth looking at: 'image only', 'little text' or 'garbled text'."""
    out = []
    for n, marker, body in split_pages(text):
        if "no text" in marker:
            out.append((n, "image only"))
            continue
        alnum = sum(c.isalnum() for c in body)
        if alnum < min_chars:
            out.append((n, "little text"))
        elif _garbled(body):
            out.append((n, "garbled text"))
    return out


# ---------- descriptions kept on disk ----------
def _cache_file(path):
    if _cache_dir is None:
        return None
    try:
        st = Path(path).stat()
    except OSError:
        return None
    key = hashlib.sha256(f"{Path(path).resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:24]
    return _cache_dir / f"{key}.json"


def cached(path):
    """{page: description} already made for this version of the file."""
    f = _cache_file(path)
    if f is None or not f.is_file():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return {int(k): v["text"] for k, v in data.get("pages", {}).items() if isinstance(v, dict) and v.get("text")}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _store(path, page, text, model):
    f = _cache_file(path)
    if f is None:
        return
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        data = {}
    data.setdefault("pages", {})[str(page)] = {"text": text, "model": model}
    data["file"] = Path(path).name
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def apply(text, descriptions):
    """The page-marked text with each description put in: an image-only page's marker becomes a normal one followed by the
    description; a page with some text keeps it and gets the description after it."""
    if not descriptions:
        return text
    out = []
    for n, marker, body in split_pages(text):
        d = descriptions.get(n)
        if d:
            marker = PAGE_MARK.format(n)
            body = (body.rstrip("\n") + "\n" if body.strip() else "\n") + f"{MARK}\n{d.strip()}\n"
        out.append(marker + body)
    return "\n".join(o.rstrip("\n") for o in out) if out else text


def pending(path, raw_text, notes_cfg):
    """Pages of a PDF that are weak and have no description yet (at most `max_pages`). Calls nothing."""
    cfg = settings(notes_cfg)
    if cfg["mode"] != "auto" or Path(path).suffix.lower() != ".pdf":
        return []
    have = cached(path)
    return [n for n, _ in weak_pages(raw_text, cfg["min_chars"]) if n not in have][: int(cfg["max_pages"])]


# ---------- rendering and describing ----------
def render_page(path, page, dpi=DEFAULTS["dpi"], max_side=DEFAULTS["max_side"]):
    """One page (1-based) as PNG bytes. Needs pymupdf (the `[pdf]` extra), like text extraction."""
    doc = _open_pdf(path)
    try:
        if not 1 <= page <= len(doc):
            raise ValueError(f"page {page} is not in {Path(path).name} ({len(doc)} pages)")
        pg = doc[page - 1]
        zoom = dpi / 72.0
        longest = max(pg.rect.width, pg.rect.height) * zoom
        if longest > max_side:
            zoom *= max_side / longest
        import pymupdf as _fitz  # already importable here: _open_pdf succeeded
        pix = pg.get_pixmap(matrix=_fitz.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()


def describe_pages(path, pages, provider, notes_cfg, log=print, check=None):
    """Describe `pages` of one PDF with `provider` and keep the answers. Returns (described, failed). A page that fails
    (the model cannot see, a bad answer) is logged and left as it was; the run goes on. A cancelled run stops between pages."""
    cfg = settings(notes_cfg)
    name = Path(path).name
    done = failed = 0
    for n in pages:
        if check:
            check()
        try:
            png = render_page(path, n, int(cfg["dpi"]), int(cfg["max_side"]))
            res = provider.describe_image(SYSTEM, PROMPT.format(page=n, name=name), png, int(cfg["max_tokens"]))
        except (LLMError, ValueError, OSError, RuntimeError) as e:
            log(f"    ! {name} p.{n}: {e}")
            failed += 1
            if isinstance(e, LLMError) and "cannot read images" in str(e):
                break                                       # the same for every page: say it once
            continue
        _store(path, n, res.text.strip(), getattr(provider, "model", ""))
        log(f"    {name} p.{n}: described")
        done += 1
    return done, failed
