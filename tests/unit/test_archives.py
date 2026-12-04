import sqlite3
import zipfile
from types import SimpleNamespace as R

import pytest

from studyhall.services import archives


def rec(key, name, rel="", status="downloaded", course=1):
    return R(key=key, filename=name, rel_path=rel, status=status, course_id=course)



def course_rows():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    return db.execute("SELECT 1 AS id, 'MOD' AS folder_rel UNION ALL SELECT 2, NULL").fetchall()


def make_zip(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return path


def test_a_zip_unpacked_beside_it_or_anywhere_in_its_module_counts_as_downloaded(tmp_path):
    (tmp_path / "MOD/Workshops/Lab 3").mkdir(parents=True)
    (tmp_path / "MOD/Other/lab 4").mkdir(parents=True)
    (tmp_path / "MOD/Lectures").mkdir(parents=True)
    (tmp_path / "MOD/Lectures/Slides.zip").write_bytes(b"x")
    recs = [rec("a", "Lab 3.zip", "MOD/Workshops/Lab 3.zip"),
            rec("b", "Lab 4.zip", status="pending"),
            rec("c", "Slides.zip", "MOD/Lectures/Slides.zip"),
            rec("d", "Lab 5.zip", "MOD/Workshops/Lab 5.zip"),
            rec("e", "notes.pdf", "MOD/Workshops/notes.pdf"),
            rec("f", "Lab 3.zip", status="ignored")]
    assert archives.extracted(tmp_path, recs, {1: "MOD"}) == {"a": "MOD/Workshops/Lab 3", "b": "MOD/Other/lab 4"}
    assert archives.extracted(tmp_path, recs, {1: "MOD"}, depth=0) == {"a": "MOD/Workshops/Lab 3"}
    x = R(settings=R(files={"zip_extracted": False}), files=R(all=lambda: recs), courses=R(tracked=lambda: course_rows()), root=tmp_path)
    assert archives.extracted_for(x) == {}
    x.settings.files = {"zip_search_depth": 1}
    assert archives.extracted_for(x) == {"a": "MOD/Workshops/Lab 3"}


def test_extract_unpacks_next_to_the_zip_without_a_doubled_top_folder(tmp_path):
    z = make_zip(tmp_path / "MOD/Lab.zip", {"Lab/": "", "Lab/a.txt": "A", "Lab/src/b.py": "B", "__MACOSX/Lab/._a.txt": "junk"})
    r = archives.extract(tmp_path, "MOD/Lab.zip")
    assert r == {"dir": "MOD/Lab", "files": 2}
    assert (tmp_path / "MOD/Lab/a.txt").read_text() == "A" and (tmp_path / "MOD/Lab/src/b.py").exists()
    assert not (tmp_path / "MOD/Lab/__MACOSX").exists() and z.exists()
    assert archives.extract(tmp_path, "MOD/Lab.zip")["dir"] == "MOD/Lab 2"


def test_extract_refuses_paths_that_leave_the_folder_and_files_outside_the_study_folder(tmp_path):
    make_zip(tmp_path / "MOD/evil.zip", {"../../escape.txt": "x"})
    with pytest.raises(ValueError, match="unsafe"):
        archives.extract(tmp_path, "MOD/evil.zip")
    assert not (tmp_path.parent / "escape.txt").exists() and not (tmp_path / "MOD/evil").exists()
    outside = make_zip(tmp_path.parent / f"{tmp_path.name}-out.zip", {"a": "b"})
    with pytest.raises(ValueError):
        archives.extract(tmp_path, "../" + outside.name)
    (tmp_path / "MOD/bad.zip").write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="damaged"):
        archives.extract(tmp_path, "MOD/bad.zip")
