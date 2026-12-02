import subprocess
from pathlib import Path

import pytest

from moodle_app.services.editor import Editor
from moodle_app.services import latex


def test_compile_requires_a_tex_file_and_local_compiler(tmp_path, monkeypatch):
    source = tmp_path / "note.tex"
    (tmp_path / "note.txt").write_text("plain text")
    source.write_text(r"\documentclass{article}\begin{document}Hello\end{document}")
    editor = Editor(tmp_path, tmp_path / "home")
    monkeypatch.setattr(latex.shutil, "which", lambda _: None)

    with pytest.raises(ValueError, match="No local LaTeX compiler found"):
        latex.compile_tex(editor, "note.tex")
    with pytest.raises(ValueError, match="choose a .tex file"):
        latex.compile_tex(editor, "note.txt")


def test_compile_runs_without_shell_escape_in_a_temporary_directory(tmp_path, monkeypatch):
    source = tmp_path / "note.tex"
    source.write_text(r"\documentclass{article}\begin{document}Hello\end{document}")
    editor = Editor(tmp_path, tmp_path / "home")
    monkeypatch.setattr(latex.shutil, "which", lambda _: "/usr/bin/pdflatex")
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(command=command, cwd=kwargs["cwd"])
        output = Path(next(arg.split("=", 1)[1] for arg in command if arg.startswith("-output-directory=")))
        (output / "source.pdf").write_bytes(b"%PDF-test")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(latex.subprocess, "run", fake_run)
    pdf = latex.compile_tex(editor, "note.tex")

    assert pdf == b"%PDF-test"
    assert "-no-shell-escape" in seen["command"]
    assert seen["cwd"] != tmp_path
    assert not list(tmp_path.glob("moodle-app-latex-*"))


def test_compile_reports_compiler_errors(tmp_path, monkeypatch):
    (tmp_path / "note.tex").write_text("not valid LaTeX")
    editor = Editor(tmp_path, tmp_path / "home")
    monkeypatch.setattr(latex.shutil, "which", lambda _: "/usr/bin/pdflatex")
    monkeypatch.setattr(latex.subprocess, "run", lambda command, **kwargs: subprocess.CompletedProcess(command, 1, "", "! Undefined control sequence."))

    with pytest.raises(ValueError, match="(?s)LaTeX compilation failed.*Undefined control sequence"):
        latex.compile_tex(editor, "note.tex")


@pytest.mark.skipif(latex.shutil.which("pdflatex") is None, reason="pdflatex is not installed")
def test_compile_with_installed_pdflatex_keeps_outputs_temporary(tmp_path):
    (tmp_path / "note.tex").write_text(r"\documentclass{article}\begin{document}Hello\end{document}")
    editor = Editor(tmp_path, tmp_path / "home")

    pdf = latex.compile_tex(editor, "note.tex")

    assert pdf.startswith(b"%PDF-")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["note.tex"]
