import pytest

from moodle_app.services.notes_search import search_notes


def test_search_notes_filters_courses_and_returns_contextual_snippets(tmp_path):
    root = tmp_path / "study"
    first = root / "Course A" / "Notes" / "Lectures" / "week.md"
    second = root / "Course B" / "Notes" / "week.tex"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    first.write_text("# Week 3\n\nA useful local search example for algorithms.")
    second.write_text("A second algorithms example.")

    result = search_notes(root, ["Course A", "Course B"], "Notes", "local algorithms", "Course A")
    assert result["total"] == 1
    assert result["results"][0]["rel"] == "Course A/Notes/Lectures/week.md"
    assert "local search example" in result["results"][0]["snippet"]

    all_courses = search_notes(root, ["Course A", "Course B"], "Notes", "algorithms")
    assert [item["module"] for item in all_courses["results"]] == ["Course A", "Course B"]


def test_search_notes_rejects_empty_queries_and_unknown_courses(tmp_path):
    with pytest.raises(ValueError, match="enter a word or phrase"):
        search_notes(tmp_path, ["Course"], "Notes", "  ")
    with pytest.raises(ValueError, match="pick a course"):
        search_notes(tmp_path, ["Course"], "Notes", "topic", "../outside")


def test_search_notes_skips_hidden_audio_and_symlinked_content(tmp_path):
    root = tmp_path / "study"
    notes = root / "Course" / "Notes"
    (notes / "Audio").mkdir(parents=True)
    (notes / ".private").mkdir()
    (notes / "Audio" / "script.md").write_text("needle")
    (notes / ".private" / "hidden.md").write_text("needle")
    outside = tmp_path / "outside.md"
    outside.write_text("needle")
    notes.mkdir(parents=True, exist_ok=True)
    (notes / "linked.md").symlink_to(outside)

    result = search_notes(root, ["Course"], "Notes", "needle")
    assert result["total"] == 0
