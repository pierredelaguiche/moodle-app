from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

MAX_SOURCE_BYTES = 2_000_000
MAX_PDF_BYTES = 20_000_000
TIMEOUT_SECONDS = 60


def compile_tex(editor, rel):
    source = editor.resolve(rel)
    if source.suffix.lower() != ".tex":
        raise ValueError("choose a .tex file")
    if source.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError("the .tex file is larger than 2 MB")
    try:
        text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise ValueError("the .tex file is not valid UTF-8") from e

    compiler = shutil.which("pdflatex")
    if not compiler:
        raise ValueError("No local LaTeX compiler found. Install TeX Live or MiKTeX with pdflatex, then try again.")

    with tempfile.TemporaryDirectory(prefix="moodle-app-latex-") as work:
        workdir = Path(work)
        tex = workdir / "source.tex"
        tex.write_text(text, encoding="utf-8")
        command = [
            compiler, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
            f"-output-directory={workdir}", str(tex),
        ]
        env = {"PATH": os.environ.get("PATH", ""), "HOME": os.path.expanduser("~"), "LANG": "C.UTF-8"}
        try:
            result = subprocess.run(command, cwd=workdir, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS, check=False)
        except subprocess.TimeoutExpired as e:
            raise ValueError(f"LaTeX compilation exceeded {TIMEOUT_SECONDS} seconds") from e
        except OSError as e:
            raise ValueError(f"Could not run pdflatex: {e}") from e
        pdf = workdir / "source.pdf"
        if result.returncode or not pdf.is_file():
            lines = (result.stdout + "\n" + result.stderr).splitlines()
            detail = "\n".join(line for line in lines if line.strip())[-3000:]
            raise ValueError("LaTeX compilation failed" + (f":\n{detail}" if detail else "."))
        if pdf.stat().st_size > MAX_PDF_BYTES:
            raise ValueError("compiled PDF is larger than 20 MB")
        return pdf.read_bytes()
