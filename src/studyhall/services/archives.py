from __future__ import annotations

import os
import shutil
import zipfile
from pathlib import Path, PurePosixPath

SUFFIXES = (".zip",)
MAX_FILES = 20000
MAX_BYTES = 4 * 2 ** 30


def is_archive(name):
    return PurePosixPath(name or "").suffix.lower() in SUFFIXES


def _stem(name):
    return PurePosixPath(name).stem.strip().lower()


def _dirs_named(base, depth=4):
    found = {}
    if not base.is_dir():
        return found
    start = len(base.parts)
    for dirpath, dirnames, _ in os.walk(base):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        if len(Path(dirpath).parts) - start >= depth:
            dirnames[:] = []
        for d in dirnames:
            found.setdefault(d.strip().lower(), Path(dirpath, d).relative_to(base).as_posix())
    return found


def extracted(root, records, course_folders, depth=4):
    root = Path(root)
    out, cache = {}, {}
    for r in records:
        name = r.filename or (PurePosixPath(r.rel_path).name if r.rel_path else "")
        if not is_archive(name) or r.status == "ignored":
            continue
        if r.status != "pending" and r.rel_path and (root / r.rel_path).exists():
            continue
        if r.rel_path:
            beside = PurePosixPath(r.rel_path).with_suffix("")
            if (root / beside).is_dir():
                out[r.key] = str(beside)
                continue
        folder = course_folders.get(r.course_id)
        if not folder:
            continue
        if folder not in cache:
            cache[folder] = _dirs_named(root / folder, depth)
        hit = cache[folder].get(_stem(name))
        if hit:
            out[r.key] = str(PurePosixPath(folder) / hit)
    return out


def extract(root, rel):
    root = Path(root).resolve()
    src = (root / rel).resolve()
    if root not in src.parents or not src.is_file() or not is_archive(src.name):
        raise ValueError("choose a .zip file inside the study folder")
    try:
        zf = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        raise ValueError("this .zip file is damaged or not a zip")
    with zf:
        infos = [i for i in zf.infolist() if not i.filename.startswith("__MACOSX/") and PurePosixPath(i.filename).name != ".DS_Store"]
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_BYTES:
            raise ValueError("this archive is too large to extract here")
        names = [PurePosixPath(i.filename) for i in infos]
        for n in names:
            if n.is_absolute() or ".." in n.parts or (n.parts and ":" in n.parts[0]):
                raise ValueError(f"unsafe path in the archive: {n}")
        tops = {n.parts[0] for n in names if n.parts}
        single = len(tops) == 1 and all(len(n.parts) > 1 or i.is_dir() for n, i in zip(names, infos))
        base = src.with_suffix("")
        dest, k = base, 2
        while dest.exists():
            dest, k = base.with_name(f"{base.name} {k}"), k + 1
        tmp = dest.with_name(f".{dest.name}.extracting")
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            for n, i in zip(names, infos):
                parts = n.parts[1:] if single else n.parts
                if not parts:
                    continue
                target = tmp.joinpath(*parts)
                if tmp.resolve() not in target.resolve().parents:
                    raise ValueError(f"unsafe path in the archive: {n}")
                if i.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(i) as fin, open(target, "wb") as fout:
                    shutil.copyfileobj(fin, fout)
            tmp.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, dest)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return {"dir": dest.relative_to(root).as_posix(), "files": sum(1 for i in infos if not i.is_dir())}


def extracted_for(x, records=None):
    opts = getattr(x.settings, "files", None) or {}
    if not opts.get("zip_extracted", True):
        return {}
    records = x.files.all() if records is None else records
    folders = {c["id"]: c["folder_rel"] for c in x.courses.tracked() if c["folder_rel"]}
    return extracted(x.root, records, folders, int(opts.get("zip_search_depth", 4)))
