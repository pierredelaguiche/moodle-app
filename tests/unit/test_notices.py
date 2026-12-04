import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_notices_list_python_and_the_pdf_library_with_licence_texts(tmp_path):
    out = tmp_path / "NOTICES.txt"
    subprocess.run([sys.executable, str(ROOT / "packaging" / "notices.py"), "--out", str(out), "--extra", "pdf"], check=True, capture_output=True)
    text = out.read_text(encoding="utf-8")
    assert text.startswith("Studyhall is MIT licensed")
    assert "License: Python Software Foundation License" in text
    assert "pypdfium2" in text and "BSD-3-Clause" in text
    assert "pymupdf" not in text.lower() and "\nstudyhall " in text
