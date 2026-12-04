
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

TEXT_SUFFIXES = {".txt", ".md", ".py", ".c", ".h", ".java", ".sql", ".sh", ".tex"}
SOURCE_SUFFIXES = {".pdf"} | TEXT_SUFFIXES
PAGE_MARK = "<!-- p.{} -->"
_PAGE_RE = re.compile(r"(?m)^<!-- p\.\d+(?::[^>]*)? -->$")


class PdfSupportMissing(RuntimeError):
    pass


def _open_pdf(path):
    try:
        import pypdfium2
    except ImportError:
        raise PdfSupportMissing("Reading PDFs needs pypdfium2:  python3 -m pip install pypdfium2")
    try:
        return pypdfium2.PdfDocument(str(path))
    except pypdfium2.PdfiumError as e:
        raise ValueError(f"{Path(path).name} could not be read as a PDF: {e}")


def pdf_support():
    try:
        import pypdfium2
        from pypdfium2 import version
        pypdfium2.PdfDocument.new().close()
        return f"PDFium {version.PDFIUM_INFO} (pypdfium2 {version.PYPDFIUM_INFO})"
    except Exception as e:
        return f"not installed ({type(e).__name__})"


def _page_text(page):
    tp = page.get_textpage()
    try:
        return (tp.get_text_range() or "").replace("\r\n", "\n").replace("\r", "\n")
    finally:
        tp.close()


def clean_pages(pages):

    lines_per_page = [[ln.strip() for ln in p.splitlines() if ln.strip()] for p in pages]
    repeated = set()
    if len(pages) >= 4:
        c = Counter(ln for lines in lines_per_page for ln in set(lines))
        repeated = {ln for ln, n in c.items() if n >= 0.6 * len(pages) and len(ln) < 80}
    out = []
    for lines in lines_per_page:
        out.append("\n".join(ln for ln in lines if ln not in repeated and not re.fullmatch(r"\d{1,3}", ln)))
    return out


_cache_dir = None


CACHE_KEEP_DAYS = 120


def configure_cache(directory):

    global _cache_dir
    _cache_dir = Path(directory) if directory else None


def prune_cache(now=None, keep_days=CACHE_KEEP_DAYS) -> int:

    import time
    if _cache_dir is None or not _cache_dir.is_dir():
        return 0
    limit, n = (now or time.time()) - keep_days * 86400, 0
    for f in _cache_dir.glob("*.txt"):
        try:
            if f.stat().st_mtime < limit:
                f.unlink()
                n += 1
        except OSError:
            pass
    return n


def _cache_file(path):
    try:
        st = path.stat()
    except OSError:
        return None
    key = hashlib.sha256(f"{path.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:24]
    return _cache_dir / f"{key}.txt"


def extract(path):

    return extract_info(path)[0]


def extract_info(path):

    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8", errors="replace"), False
    cf = _cache_file(path) if _cache_dir else None
    if cf is not None and cf.is_file():
        try:
            text = cf.read_text(encoding="utf-8")
            try:
                os.utime(cf)
            except OSError:
                pass
            return text, True
        except OSError:
            pass
    text = _extract_pdf(path)
    if cf is not None:
        try:
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(text, encoding="utf-8")
        except OSError:
            pass
    return text, False


def _extract_pdf(path):
    doc = _open_pdf(path)
    try:
        pages = [_page_text(doc[i]) for i in range(len(doc))]
    finally:
        doc.close()
    out = []
    for i, txt in enumerate(clean_pages(pages), 1):
        out.append(PAGE_MARK.format(i) if txt.strip() else f"<!-- p.{i}: no text (image only) -->")
        if txt.strip():
            out.append(txt)
    return "\n".join(out)


def has_text(text):

    return bool(_PAGE_RE.sub("", text).strip())


def split_text(text, max_chars):

    if len(text) <= max_chars:
        return [text]
    starts = [m.start() for m in _PAGE_RE.finditer(text)] or [0]
    if starts[0] != 0:
        starts.insert(0, 0)
    blocks = [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]
    chunks, cur = [], ""
    for b in blocks:
        while len(b) > max_chars:
            cut = b.rfind("\n", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(b[:cut])
            b = b[cut:]
        if len(cur) + len(b) > max_chars and cur:
            chunks.append(cur)
            cur = ""
        cur += b
    if cur.strip():
        chunks.append(cur)
    return chunks
