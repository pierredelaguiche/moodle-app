
import hashlib
import json
import re
import struct
import zlib
from pathlib import Path

from .extract import _PAGE_RE, PAGE_MARK, _open_pdf
from ..llm.providers import LLMError

DEFAULTS = {
    "mode": "off",
    "min_chars": 40,
    "max_pages": 30,
    "dpi": 110,
    "max_side": 1600,
    "max_tokens": 700,
}
MARK = "[Slide image, described by the vision model]"
SYSTEM = ("You read one lecture slide shown as a picture, for a student's study notes. Describe only what is visible: the title, "
          "all text, formulas as LaTeX between dollar signs, each diagram or plot (axes, labels, shapes, arrows and what they "
          "mean), and tables. Do not add facts that are not on the slide. If the picture is blank or unreadable, say so in one line.")
PROMPT = "This is page {page} of the slide deck \"{name}\". Describe it for study notes. Be exact and concise."

_PAGE_SPLIT = re.compile(r"(?m)^(<!-- p\.(\d+)(?::[^>]*)? -->)$")
_cache_dir = None


def settings(notes_cfg):

    return {**DEFAULTS, **((notes_cfg or {}).get("pages") or {})}


def enabled(notes_cfg):
    return settings(notes_cfg).get("mode") == "auto"


def configure_cache(directory):

    global _cache_dir
    _cache_dir = Path(directory) if directory else None


def split_pages(text):

    parts = _PAGE_SPLIT.split(text)
    return [(int(parts[i + 1]), parts[i], parts[i + 2]) for i in range(1, len(parts) - 2, 3)]


def _garbled(body):

    chars = [c for c in body if not c.isspace()]
    if not chars:
        return False
    if sum(c.isalnum() for c in chars) / len(chars) < 0.5:
        return True
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    return len(lines) >= 8 and sum(len(ln) <= 2 for ln in lines) / len(lines) > 0.6


def weak_pages(text, min_chars=DEFAULTS["min_chars"]):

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

    cfg = settings(notes_cfg)
    if cfg["mode"] != "auto" or Path(path).suffix.lower() != ".pdf":
        return []
    have = cached(path)
    return [n for n, _ in weak_pages(raw_text, cfg["min_chars"]) if n not in have][: int(cfg["max_pages"])]



def render_page(path, page, dpi=DEFAULTS["dpi"], max_side=DEFAULTS["max_side"]):

    doc = _open_pdf(path)
    try:
        if not 1 <= page <= len(doc):
            raise ValueError(f"page {page} is not in {Path(path).name} ({len(doc)} pages)")
        pg = doc[page - 1]
        zoom = dpi / 72.0
        longest = max(pg.get_size()) * zoom
        if longest > max_side:
            zoom *= max_side / longest
        bmp = pg.render(scale=zoom, rev_byteorder=True, fill_color=(255, 255, 255, 255))
        return _png(bmp.width, bmp.height, bmp.stride, bmp.n_channels, bytes(bmp.buffer))
    finally:
        doc.close()


def _png(width, height, stride, channels, raw):
    rows = b"".join(b"\x00" + raw[y * stride:y * stride + width * channels] for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    color = {1: 0, 3: 2, 4: 6}[channels]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def describe_pages(path, pages, provider, notes_cfg, log=print, check=None):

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
                break
            continue
        _store(path, n, res.text.strip(), getattr(provider, "model", ""))
        log(f"    {name} p.{n}: described")
        done += 1
    return done, failed
