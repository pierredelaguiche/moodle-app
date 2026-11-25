"""Slide images: weak-page detection, rendering, descriptions in the notes, and the confirm before anything is sent."""
import pymupdf
import pytest

from moodle_app.llm.providers import LLMError, Provider, Result
from moodle_app.notes import pages, planner
from moodle_app.notes.extract import extract
from test_notes import _ctx, make_pdf, notes_cli, store_for

GOOD = "Dijkstra's algorithm finds shortest paths from one source in a weighted graph with non-negative edges."


class Seer(Provider):
    name, model, remote, base_url, sees = "seer", "vision-1", False, "http://localhost:1", True

    def __init__(self):
        self.calls, self.images = [], []

    def complete(self, system, prompt, max_tokens):
        self.calls.append(prompt)
        return Result("# Notes\n\nbody (p.1)", 100, 30)

    def describe_image(self, system, prompt, image, max_tokens, mime="image/png"):
        self.images.append(image)
        return Result("A graph with nodes A, B, C and weighted edges.", 300, 20)


class Blind(Seer):
    sees = False

    def describe_image(self, *a, **k):
        return Provider.describe_image(self, *a, **k)


@pytest.fixture
def deck(tmp_path):
    m = tmp_path / "CSCI.999 Test Module"
    make_pdf(m / "Lectures" / "Week 01" / "01 Graphs.pdf", [GOOD, "", "a"])
    return m


@pytest.fixture(autouse=True)
def _cache(tmp_path):
    pages.configure_cache(tmp_path / "pagecache")
    yield
    pages.configure_cache(None)


def test_weak_pages_flags_missing_short_and_garbled_text():
    garbled = "\n".join("ab"[i % 2] for i in range(60)) + "\n" + "∑∫→⊕⊗≈∂" * 20          # diagram labels torn into one-letter lines
    text = (f"<!-- p.1 -->\n{GOOD}\n<!-- p.2: no text (image only) -->\n<!-- p.3 -->\nFig 1\n<!-- p.4 -->\n{garbled}\n")
    assert pages.weak_pages(text) == [(2, "image only"), (3, "little text"), (4, "garbled text")]


def test_apply_puts_descriptions_where_the_page_is():
    text = f"<!-- p.1 -->\n{GOOD}\n<!-- p.2: no text (image only) -->\n"
    out = pages.apply(text, {2: "A tree diagram."})
    assert "<!-- p.2 -->" in out and "no text" not in out and "A tree diagram." in out and GOOD in out


def test_render_page_gives_a_png(deck):
    png = pages.render_page(deck / "Lectures" / "Week 01" / "01 Graphs.pdf", 1)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    with pytest.raises(ValueError):
        pages.render_page(deck / "Lectures" / "Week 01" / "01 Graphs.pdf", 9)


def test_off_by_default_nothing_pending(deck):
    p = planner.build_plan(deck, planner.parse_what("lectures"), None, {}, store_for(deck).all(), log=lambda *_: None)
    assert p.page_count == 0 and not p.needs_confirm()


def test_pending_pages_counted_and_confirm_required(deck):
    cfg = {"pages": {"mode": "auto"}}
    p = planner.build_plan(deck, planner.parse_what("lectures"), None, cfg, store_for(deck).all(), log=lambda *_: None)
    assert list(p.pending_pages.values()) == [[2, 3]] and p.needs_confirm()


def test_describe_pages_caches_and_continues_after_a_failure(deck):
    src = deck / "Lectures" / "Week 01" / "01 Graphs.pdf"
    seer, logs = Seer(), []
    assert pages.describe_pages(src, [2, 3], seer, {}, log=logs.append) == (2, 0)
    assert pages.cached(src) == {2: "A graph with nodes A, B, C and weighted edges.", 3: "A graph with nodes A, B, C and weighted edges."}
    assert pages.pending(src, extract(src), {"pages": {"mode": "auto"}}) == []     # nothing left to send
    blind, logs = Blind(), []
    assert pages.describe_pages(src, [2, 3], blind, {}, log=logs.append) == (0, 1) and len(logs) == 1      # says it once


def test_run_describes_then_writes_notes_from_the_descriptions(deck):
    seer, logs = Seer(), []
    code = notes_cli.run(deck.name, {"notes": {"pages": {"mode": "auto"}}}, deck.parent, deck, log=logs.append, what="lectures", yes=True, provider=seer)
    assert code == 0 and len(seer.images) == 2
    assert any("weighted edges" in c for c in seer.calls), "the notes model reads the description"
    assert (deck / "Notes" / "Lectures" / "Week 01.md").exists()
    seer.images.clear()
    notes_cli.run(deck.name, {"notes": {"pages": {"mode": "auto"}}}, deck.parent, deck, log=logs.append, what="lectures", yes=True, force=True, provider=seer)
    assert seer.images == [], "a page is described once"


def test_run_asks_before_sending_images_and_stops_on_a_blind_model(deck):
    seer, logs = Seer(), []
    code = notes_cli.run(deck.name, {"notes": {"pages": {"mode": "auto"}}}, deck.parent, deck, log=logs.append, what="lectures",
                         interactive=True, input_fn=lambda *_: "n", provider=seer)
    assert code == 1 and seer.images == [] and not (deck / "Notes").exists()
    logs.clear()
    code = notes_cli.run(deck.name, {"notes": {"pages": {"mode": "auto"}}}, deck.parent, deck, log=logs.append, what="lectures", yes=True, provider=Blind())
    assert code == 1 and any("cannot read pictures" in m for m in logs) and not (deck / "Notes").exists()
