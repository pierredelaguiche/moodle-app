import argparse
import importlib.metadata as md
import json
import re
import subprocess
import sys
import sysconfig
from pathlib import Path

NAMES = re.compile(r"^(licen[cs]e|copying|notice|copyright|authors)", re.I)
RULE = "=" * 78


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def closure(root, extras):
    seen, todo, out = set(), [(root, set(extras))], []
    while todo:
        name, want = todo.pop()
        key = norm(name)
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        out.append(dist)
        for req in dist.requires or []:
            spec, _, marker = req.partition(";")
            m = re.search(r'extra\s*==\s*"([^"]+)"', marker)
            if m and m.group(1) not in want:
                continue
            todo.append((re.split(r"[\s\[<>=!~;(]", spec.strip(), 1)[0], set()))
    return out


def python_section():
    paths = [Path(sysconfig.get_paths()["stdlib"]) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE.txt"]
    text = next((p.read_text(encoding="utf-8", errors="replace") for p in paths if p.is_file()), "")
    return [f"Python {sys.version.split()[0]}", "License: Python Software Foundation License (PSF-2.0)",
            text or "https://docs.python.org/3/license.html"]


def dist_section(dist, skip):
    name = dist.metadata["Name"]
    lic = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
    files = [f for f in dist.files or [] if ".dist-info" in str(f) and (NAMES.match(f.name) or "/licenses/" in str(f).replace("\\", "/"))]
    out = [f"{name} {dist.version}", f"License: {lic}".rstrip()]
    if norm(name) in skip:
        return out
    for f in sorted(files, key=str):
        p = Path(dist.locate_file(f))
        if p.is_file():
            out += [f"--- {f.name} ---", p.read_text(encoding="utf-8", errors="replace").strip()]
    return out


def cargo_sections(manifest):
    meta = json.loads(subprocess.run(["cargo", "metadata", "--format-version", "1", "--locked", "--manifest-path", str(manifest)],
                                     check=True, capture_output=True, text=True).stdout)
    root = meta["resolve"]["root"]
    nodes = {n["id"]: n for n in meta["resolve"]["nodes"]}
    keep, todo = set(), [root]
    while todo:
        i = todo.pop()
        if i in keep:
            continue
        keep.add(i)
        for d in nodes[i]["deps"]:
            if any(k["kind"] in (None, "normal") for k in d["dep_kinds"]):
                todo.append(d["pkg"])
    out = []
    for p in sorted((p for p in meta["packages"] if p["id"] in keep and p["id"] != root), key=lambda p: (p["name"], p["version"])):
        sec = [f"{p['name']} {p['version']} (Rust crate)", f"License: {p.get('license') or 'see files'}"]
        folder = Path(p["manifest_path"]).parent
        for f in sorted(folder.iterdir()):
            if f.is_file() and NAMES.match(f.name):
                sec += [f"--- {f.name} ---", f.read_text(encoding="utf-8", errors="replace").strip()]
        out.append(sec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--cargo")
    args = ap.parse_args()
    sections = [python_section()]
    sections += [dist_section(d, {"studyhall"}) for d in closure("studyhall", args.extra)]
    if args.cargo:
        sections += cargo_sections(args.cargo)
    head = ["Studyhall is MIT licensed (see LICENSE). This file lists the third-party software included in this download",
            "and their licence texts.", ""]
    seen, body = {}, []
    for sec in sections:
        lines, i, title = sec[:2], 2, sec[0]
        while i < len(sec):
            if sec[i].startswith("--- ") and i + 1 < len(sec):
                key = re.sub(r"\s+", " ", sec[i + 1]).strip()
                if key in seen:
                    lines.append(f"{sec[i]} same text as {seen[key]}")
                else:
                    seen[key] = f"{title} ({sec[i][4:-4]})"
                    lines += [sec[i], sec[i + 1]]
                i += 2
            else:
                lines.append(sec[i])
                i += 1
        body.append("\n".join(lines))
    Path(args.out).write_text("\n".join(head) + ("\n\n" + RULE + "\n").join(body) + "\n", encoding="utf-8")
    print(f"{len(sections)} components -> {args.out}")


if __name__ == "__main__":
    main()
