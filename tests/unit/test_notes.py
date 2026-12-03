import json
from pathlib import Path

import pymupdf
import pytest

from moodle_app import config, db
from moodle_app.db import repos
from moodle_app.llm.providers import Result, Provider
from moodle_app.notes import planner as notes, prompts
from moodle_app.notes.extract import extract, split_text, clean_pages
from moodle_app.services import notes as notes_service
from moodle_app.services.context import Ctx
import json


def _ctx(root, cfg, log):
    home = Path(root).parent / "home"
    home.mkdir(exist_ok=True)
    (home / "config.json").write_text(json.dumps({"dest_root": str(root), **(cfg or {})}))
    s = config.load(home)
    conn = db.connect(s.db_path)
    db.migrate(conn)
    return Ctx(s, conn, None, log=log)


class notes_cli:

    @staticmethod
    def run(name, cfg, root, here, log=print, **kw):
        return notes_service.run_notes(_ctx(root, cfg, log), name, **kw)

    @staticmethod
    def resolve_module(root, name):
        try:
            return notes_service.resolve_module(root, name)
        except ValueError as e:
            raise SystemExit(str(e))


def store_for(module):
    ctx = _ctx(module.parent, {}, lambda *_: None)
    return ctx.notes_manifest


def make_pdf(path, pages):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for t in pages:
        pg = doc.new_page()
        for i, line in enumerate((t or "").split("\n") if t else []):
            pg.insert_text((72, 72 + 12 * i), line, fontsize=9)
    doc.save(str(path))
    doc.close()


class Fake(Provider):
    name, model, remote, base_url = "fake", "fake-1", False, "http://localhost:1"

    def __init__(self, code=None):
        self.calls, self.code = [], code

    def complete(self, system, prompt, max_tokens):
        self.calls.append(prompt)
        if "Python file" in prompt:
            return Result(self.code if self.code is not None else "```python\ndef q1():\n    raise NotImplementedError\n```", 50, 20)
        return Result("# Notes\n\nbody (p.1)", 100, 30)


class LatexFake(Provider):
    name, model, remote, base_url = "fake", "latex-fake", False, "http://localhost:1"

    def __init__(self):
        self.calls = []

    def complete(self, system, prompt, max_tokens):
        self.calls.append((system, prompt))
        assert "LaTeX body fragment only" in system
        assert "Format (LaTeX body, no preamble)" in prompt
        return Result(r"\section{Topic}" + "\n" + r"\begin{itemize}\item Fact\end{itemize}", 50, 20)


@pytest.fixture
def module(tmp_path):
    m = tmp_path / "CSCI.999 Test Module"
    make_pdf(m / "Lectures" / "Week 01" / "01 Intro.pdf", ["Intro slide text", "Second slide"])
    make_pdf(m / "Lectures" / "Week 02" / "02 Trees.pdf", ["Trees are graphs"])
    make_pdf(m / "Workshops" / "Week 01" / "Workshop 1.pdf", ["Q1. Write f(x)."])
    make_pdf(m / "Lectures" / "_old_versions" / "old.pdf", ["old"])
    make_pdf(m / "Exams" / "mock.pdf", ["exam"])
    return m


def plan_of(m, what="all", week=None, **kw):
    return notes.build_plan(m, notes.parse_what(what), week, kw.get("cfg"), store_for(m).all(), force=kw.get("force", False))


def test_extract_page_markers_and_image_only(tmp_path):
    p = tmp_path / "a.pdf"
    make_pdf(p, ["hello", "", "world"])
    t = extract(p)
    assert "<!-- p.1 -->\nhello" in t and "<!-- p.2: no text (image only) -->" in t and "<!-- p.3 -->\nworld" in t


def test_clean_pages_removes_repeated_headers_and_numbers():
    pages = [f"COURSE HEADER\nbody {i}\n{i}" for i in range(1, 6)]
    out = clean_pages(pages)
    assert all("COURSE HEADER" not in p for p in out) and out[2] == "body 3"


def test_split_text_roundtrip():
    text = "".join(f"<!-- p.{i} -->\n" + "x" * 90 + "\n" for i in range(1, 30))
    chunks = split_text(text, 500)
    assert len(chunks) > 3 and "".join(chunks) == text and all(len(c) <= 500 for c in chunks)
    long_page = "<!-- p.1 -->\n" + "\n".join("y" * 40 for _ in range(100))
    c2 = split_text(long_page, 300)
    assert "".join(c2) == long_page and all(len(c) <= 300 for c in c2)


def test_plan_discovers_only_course_material(module):
    p = plan_of(module)
    outs = sorted(j.out.relative_to(module).as_posix() for j in p.jobs)
    assert outs == ["Notes/Lectures/Week 01.md", "Notes/Lectures/Week 02.md", "Notes/Study guide.md",
                    "Notes/Workshops/Week 01 - summary.md", "Notes/Workshops/Workshop_1.py"]
    kinds = [j.kind for j in p.jobs]
    assert kinds.count("lecture_notes") == 2 and kinds.count("workshop_summary") == 1 and kinds.count("workshop_code") == 1
    assert "old.pdf" not in " ".join(str(j.source) for j in p.jobs) and "mock.pdf" not in " ".join(str(j.source) for j in p.jobs)
    assert not (module / "Notes").exists(), "planning must not write anything"


def test_week_filter_and_guide_skipped(module):
    p = plan_of(module, week=2)
    assert [j.kind for j in p.jobs] == ["lecture_notes"] and p.jobs[0].week == 2


def test_dry_run_calls_nothing_and_writes_nothing(module):
    f = Fake()
    logs = []
    rc = notes_cli.run("CSCI.999", {}, module.parent, module.parent, dry_run=True, provider=f, log=logs.append)
    assert rc == 0 and f.calls == [] and not (module / "Notes").exists()
    assert "Dry run" in logs[-1] and "fake" in "\n".join(logs)


def test_generate_lectures_workshops_and_guide(module):
    f = Fake()
    rc = notes_cli.run("CSCI.999", {}, module.parent, module.parent, yes=True, provider=f, log=lambda *_: None)
    assert rc == 0
    n = module / "Notes"
    lec = (n / "Lectures" / "Week 01.md").read_text()
    assert lec.startswith("---\nmodule: CSCI.999 Test Module\nweek: 1\nsource: Lectures/Week 01/01 Intro.pdf") and "body (p.1)" in lec
    code = (n / "Workshops" / "Workshop_1.py").read_text()
    assert "```" not in code and "def q1()" in code and code.startswith("# generated by moodle-app")
    compile(code, "x", "exec")
    assert (n / "Workshops" / "Week 01 - summary.md").exists() and (n / "Study guide.md").exists()
    guide_prompt = f.calls[-1]
    assert "Week 1 lectures" in guide_prompt and "Week 1 workshops" in guide_prompt
    assert "module: CSCI.999" not in guide_prompt, "front matter must not be sent to the guide"
    assert set(store_for(module).all()) >= {"CSCI.999 Test Module/Notes/Lectures/Week 01.md", "CSCI.999 Test Module/Notes/Study guide.md"}


def test_latex_notes_are_opt_in_and_keep_markdown_as_the_default(module):
    latex = LatexFake()
    args = ("CSCI.999", {"notes": {"format": "latex"}}, module.parent, module.parent)
    assert notes_cli.run(*args, what="lectures", yes=True, provider=latex, log=lambda *_: None) == 0

    output = module / "Notes" / "Lectures" / "Week 01.tex"
    text = output.read_text()
    assert text.startswith("% generated by moodle-app notes")
    assert "\\documentclass{article}" in text and "\\begin{document}" in text and "\\end{document}" in text
    assert "\\section{Topic}" in text and not text.startswith("---")
    from moodle_app.services import tracker
    ctx = _ctx(module.parent, {"notes": {"format": "latex"}}, lambda *_: None)
    assert tracker.notes_by_source(ctx, module.name)["Lectures/Week 01/01 Intro.pdf"].endswith("Week 01.tex")
    assert plan_of(module).jobs[0].out.suffix == ".md"
    from moodle_app.services.editor import Editor
    from moodle_app.services import latex
    if latex.shutil.which("pdflatex"):
        assert latex.compile_tex(Editor(module.parent, module.parent / "home"), f"{module.name}/Notes/Lectures/Week 01.tex").startswith(b"%PDF-")


def test_latex_term_notes_keep_source_lists_for_tracker(module):
    from moodle_app.services import tracker
    args = ("CSCI.999", {"notes": {"format": "latex"}}, module.parent, module.parent)
    assert notes_cli.run(*args, what="lectures", group="term", yes=True, provider=LatexFake(), log=lambda *_: None) == 0
    out = module / "Notes" / "Lectures" / "Lectures - all weeks.tex"
    text = out.read_text()
    assert "% sources:" in text and "%   - Lectures/Week 01/01 Intro.pdf" in text
    ctx = _ctx(module.parent, {"notes": {"format": "latex"}}, lambda *_: None)
    assert tracker.notes_by_source(ctx, module.name)["Lectures/Week 01/01 Intro.pdf"].endswith("Lectures - all weeks.tex")


def test_study_guide_prefers_the_selected_note_format(module):
    notes_dir = module / "Notes" / "Lectures"
    notes_dir.mkdir(parents=True)
    (notes_dir / "Week 04.md").write_text("---\nweek: 4\n---\n\nMarkdown version")
    (notes_dir / "Week 04.tex").write_text("% generated by moodle-app notes\n% week: 4\n\n\\section{TeX version}")

    items = notes.guide_inputs(module, module / "Notes", "latex")

    assert len(items) == 1 and "TeX version" in items[0] and "Markdown version" not in items[0]
    with pytest.raises(ValueError, match="notes.format"):
        notes.notes_config({"format": "pdf"})


def test_second_run_is_free(module):
    f = Fake()
    args = ("CSCI.999", {}, module.parent, module.parent)
    notes_cli.run(*args, yes=True, provider=f, log=lambda *_: None)
    n = len(f.calls)
    logs = []
    notes_cli.run(*args, yes=True, provider=f, log=logs.append)
    assert len(f.calls) == n and "0 to generate" in "\n".join(logs)


def test_edited_file_is_never_overwritten(module):
    f = Fake()
    args = ("CSCI.999", {}, module.parent, module.parent)
    notes_cli.run(*args, what="lectures", yes=True, provider=f, log=lambda *_: None)
    mine = module / "Notes" / "Lectures" / "Week 01.md"
    mine.write_text(mine.read_text() + "\nMY OWN ADDITION\n")

    make_pdf(module / "Lectures" / "Week 01" / "01 Intro.pdf", ["changed"])
    logs = []
    notes_cli.run(*args, what="lectures", yes=True, provider=f, log=logs.append)
    assert "MY OWN ADDITION" in mine.read_text() and "KEPT" in "\n".join(logs)

    notes_cli.run(*args, what="lectures", yes=True, force=True, provider=f, log=lambda *_: None)
    assert "MY OWN ADDITION" not in mine.read_text() and "MY OWN ADDITION" in (mine.with_name(mine.name + ".bak")).read_text()


def test_untouched_file_refreshes_when_source_changes(module):
    f = Fake()
    args = ("CSCI.999", {}, module.parent, module.parent)
    notes_cli.run(*args, what="lectures", yes=True, provider=f, log=lambda *_: None)
    n = len(f.calls)
    make_pdf(module / "Lectures" / "Week 02" / "02 Trees.pdf", ["Trees are graphs", "and a new slide"])
    notes_cli.run(*args, what="lectures", yes=True, provider=f, log=lambda *_: None)
    assert len(f.calls) == n + 1


def test_file_not_written_by_tool_is_kept(module):
    (module / "Notes" / "Lectures").mkdir(parents=True)
    (module / "Notes" / "Lectures" / "Week 01.md").write_text("handwritten")
    f = Fake()
    notes_cli.run("CSCI.999", {}, module.parent, module.parent, what="lectures", yes=True, provider=f, log=lambda *_: None)
    assert (module / "Notes" / "Lectures" / "Week 01.md").read_text() == "handwritten" and len(f.calls) == 1


def test_confirmation_gate(module):
    args = ("CSCI.999", {}, module.parent, module.parent)

    f2 = Fake()
    assert notes_cli.run(*args, what="lectures", provider=f2, interactive=False, log=lambda *_: None) == 0 and f2.calls

    f = Fake()
    assert notes_cli.run(*args, what="guide", provider=f, interactive=False, log=lambda *_: None) == 1 and f.calls == []
    assert notes_cli.run(*args, what="guide", provider=f, interactive=True, input_fn=lambda q: "n", log=lambda *_: None) == 1 and f.calls == []
    assert notes_cli.run(*args, what="guide", provider=f, interactive=True, input_fn=lambda q: "y", log=lambda *_: None) == 0 and f.calls


def test_token_threshold_triggers_confirmation(module):
    f = Fake()
    cfg = {"notes": {"confirm_tokens": 10}}
    rc = notes_cli.run("CSCI.999", cfg, module.parent, module.parent, what="lectures", provider=f, interactive=False, log=lambda *_: None)
    assert rc == 1 and f.calls == []


def test_long_source_is_split_and_guide_batched(module):
    make_pdf(module / "Lectures" / "Week 03" / "03 Big.pdf", ["\n".join(" ".join(f"w{i}x{k}y{j}" for j in range(8)) for k in range(55)) for i in range(10)])
    cfg = {"notes": {"max_input_tokens": 3000}}
    f = Fake()
    p = notes.build_plan(module, notes.parse_what("lectures"), None, cfg["notes"])
    big = next(j for j in p.jobs if j.title == "Week 3 lectures")
    assert len(big.texts) > 1 and "split" in big.note and "".join(big.texts) == extract(big.source)
    notes.execute(p, f, store_for(module), log=lambda *_: None)
    assert sum("Part 2 of" in c for c in f.calls) >= 1

    notes.execute(notes.build_plan(module, notes.parse_what("guide"), None, cfg["notes"], store_for(module).all()), f, store_for(module), log=lambda *_: None)
    assert (module / "Notes" / "Study guide.md").exists()


def test_guide_batches_and_merge(module):
    class Long(Fake):
        def complete(self, system, prompt, max_tokens):
            r = super().complete(system, prompt, max_tokens)
            return Result("line of notes\n" * 300 if "Partial" not in prompt and "Condense" not in prompt else "GUIDE PART", 1, 1)
    f = Long()
    cfg = {"notes": {"max_input_tokens": 2000}}
    notes.execute(notes.build_plan(module, notes.parse_what("lectures"), None, cfg["notes"]), f, store_for(module), log=lambda *_: None)
    p = notes.build_plan(module, notes.parse_what("guide"), None, cfg["notes"])
    assert "partial guides" in p.jobs[0].note
    f.calls.clear()
    notes.execute(p, f, store_for(module), log=lambda *_: None)
    assert sum("Condense" in c for c in f.calls) >= 2 and "Partial guides" in f.calls[-1]
    assert (module / "Notes" / "Study guide.md").read_text().endswith("GUIDE PART\n")


def test_guide_without_notes_is_skipped(module):
    p = plan_of(module, what="guide")
    assert p.jobs[0].status == "kept" and "generate lectures" in p.jobs[0].note


def test_bad_code_is_written_with_warning(module):
    f = Fake(code="def broken(:\n  pass")
    notes_cli.run("CSCI.999", {}, module.parent, module.parent, what="code", yes=True, provider=f, log=lambda *_: None)
    assert "does not parse" in (module / "Notes" / "Workshops" / "Workshop_1.py").read_text()


def test_prompt_override_and_single_pass_render(tmp_path, module):
    d = tmp_path / "pr"
    d.mkdir()
    (d / "lecture_notes.md").write_text("CUSTOM {{title}} :: {{text}}")
    v, tpl = prompts.get("lecture_notes", d)
    assert v.startswith("custom-")
    assert prompts.render(tpl, title="T", text="has {{title}} inside") == "CUSTOM T :: has {{title}} inside"
    f = Fake()
    notes_cli.run("CSCI.999", {"notes": {"prompts_dir": str(d)}}, module.parent, module.parent, what="lectures", yes=True,
                  provider=f, log=lambda *_: None)
    assert f.calls[0].startswith("CUSTOM Week 1 lectures")


def test_scanned_pdf_without_text_is_not_sent(module):
    make_pdf(module / "Lectures" / "Week 04" / "04 Scan.pdf", ["", ""])
    p = plan_of(module, what="lectures")
    job = next(j for j in p.jobs if j.title == "Week 4 lectures")
    assert job.status == "kept" and "no text" in job.note


def test_one_note_per_week_from_every_file_of_that_week(module):
    make_pdf(module / "Lectures" / "Week 01" / "01b More.pdf", ["More intro"])
    make_pdf(module / "Workshops" / "Week 01" / "Workshop 1b.pdf", ["Q2. Prove it."])
    make_pdf(module / "Lectures" / "Misc" / "Extra reading.pdf", ["no week anywhere"])
    make_pdf(module / "Lectures" / "lecture_w03_graphs.pdf", ["Graphs"])
    p = plan_of(module, what="lectures,summaries")
    by = {j.out.relative_to(module).as_posix(): j for j in p.jobs}
    wk1 = by["Notes/Lectures/Week 01.md"]
    assert [f.name for f in wk1.sources] == ["01 Intro.pdf", "01b More.pdf"] and "2 files" in wk1.note
    assert "=== File: 01 Intro.pdf ===" in wk1.texts[0] and "=== File: 01b More.pdf ===" in wk1.texts[0]
    assert len(by["Notes/Workshops/Week 01 - summary.md"].sources) == 2
    assert "Notes/Lectures/Week 03.md" in by and "Notes/Lectures/Extra reading.md" in by

    hint = {str(module / "Lectures" / "Misc" / "Extra reading.pdf"): 2}
    p2 = notes.build_plan(module, notes.parse_what("lectures"), None, {}, week_hint=hint)
    assert [f.name for f in next(j for j in p2.jobs if j.title == "Week 2 lectures").sources] == ["02 Trees.pdf", "Extra reading.pdf"]

    f = Fake()
    notes.execute(p, f, store_for(module), log=lambda *_: None)
    txt = (module / "Notes" / "Lectures" / "Week 01.md").read_text()
    assert "week: 1\nsources:\n  - Lectures/Week 01/01 Intro.pdf\n  - Lectures/Week 01/01b More.pdf\n" in txt
    assert sum("Week 1 lectures" in c for c in f.calls) == 1


def test_resolve_module(module):
    assert notes_cli.resolve_module(module.parent, "csci.999") == module
    with pytest.raises(SystemExit):
        notes_cli.resolve_module(module.parent, "nothing")


def test_usage_summary_is_data_and_the_cli_keeps_its_sentence(tmp_path):
    from helpers import close_env, make_env
    from moodle_app.services import usage
    e = make_env(tmp_path)
    try:
        assert usage.summary(e.ctx) == {"five_hour": None, "seven_day": None, "overage": None, "seen": None, "app_tokens_7d": 0}
        assert "not known yet" in usage.cli_line(e.ctx)
        now = e.ctx.clock()
        usage.save_limits(e.ctx, {"seen": now, "status": "allowed", "overage": "rejected", "using_overage": False,
                                  "windows": {"five_hour": {"util": 0.42, "resets": now + 3600, "status": "allowed"},
                                              "seven_day": {"util": 0.1, "resets": now - 60, "status": "allowed"}}})
        rid = e.ctx.history.start("notes", now - 3600)
        e.ctx.history.finish(rid, now - 3500, True, None, {"in": 1200, "out": 300})
        e.ctx.conn.commit()
        u = usage.summary(e.ctx)
        assert u["five_hour"] == {"util": 0.42, "resets": now + 3600}
        assert u["seven_day"] == {"util": 0.0, "resets": None}
        assert (u["overage"], u["seen"], u["app_tokens_7d"]) == ("rejected", now, 1500)
        json.dumps(u)
        ln = usage.cli_line(e.ctx)
        assert "5-hour 42%" in ln and "7-day 0%" in ln and "extra usage off" in ln and "1,500 tokens" in ln
        assert not usage.stale(usage.load_limits(e.ctx), now)
    finally:
        close_env(e)


def test_notes_and_the_study_guide_can_use_different_models(module, monkeypatch):

    import sys
    fake = [sys.executable, str(Path(__file__).resolve().parent.parent / "fake_cli.py")]
    log = module.parent / "cli.jsonl"
    cfg = {"llm": {"provider": "cli", "command": fake + ["notes"], "model": "small", "local": True, "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "# Notes\n\nbody"},
                   "tasks": {"guide": {"provider": "cli", "command": fake + ["guide", "{model}"], "model": "big", "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "# Guide"}}}}}
    lines = []
    assert notes_cli.run("CSCI.999", cfg, module.parent, module.parent, what="lectures,guide", yes=True, log=lines.append) == 0
    runs = [json.loads(ln)["args"] for ln in log.read_text().splitlines()]
    assert runs.count(["notes"]) == 2 and runs[-1] == ["guide", "big"]
    said = "\n".join(lines)
    assert "model small [local" in said and "command, model big" in said
    assert "\nmodel: small\n" in (module / "Notes" / "Lectures" / "Week 01.md").read_text()
    assert "\nmodel: big\n" in (module / "Notes" / "Study guide.md").read_text()
    assert notes.task_of("study_guide") == "guide" and notes.task_of("lecture_notes") == notes.task_of("workshop_code") == "notes"



def term_plan(m, what="lectures,summaries", **kw):
    return notes.build_plan(m, notes.parse_what(what), kw.pop("week", None), kw.pop("cfg", None), store_for(m).all(), group="term", **kw)


def test_term_grouping_makes_one_job_per_category_with_its_own_key_and_path(module):
    plan = term_plan(module, "lectures,summaries,code")
    by = {j.key: j for j in plan.jobs}
    assert set(by) == {"lecture_notes|term", "workshop_summary|term", "workshop_code|Workshops/Week 01/Workshop 1.pdf"}
    lec, ws = by[notes.term_key("lecture_notes")], by[notes.term_key("workshop_summary")]
    assert (lec.kind, lec.base, lec.title, lec.week) == ("category_notes", "lecture_notes", "Lectures, all weeks", None)
    assert lec.out == module / "Notes" / "Lectures" / "Lectures - all weeks.md" and ws.out == module / "Notes" / "Workshops" / "Workshops - all weeks.md"
    assert [f.name for f in lec.sources] == ["01 Intro.pdf", "02 Trees.pdf"] and lec.via == "files" and lec.note == "from 2 files"
    assert "### Week 1" in lec.texts[0] and "### Week 2" in lec.texts[0] and lec.texts[0].index("Week 1") < lec.texts[0].index("Week 2")
    assert lec.runs and lec.in_tokens > 0 and lec.out_tokens == 8000
    assert "category_notes" not in notes.parse_what("all") and notes.task_of("category_notes") == "notes"

    assert [j.key for j in term_plan(module, "lectures", week=2).jobs] == ["lecture_notes|term"]
    assert [j.key for j in term_plan(module, select={"workshop_summary|term"}).jobs] == ["workshop_summary|term"]
    cut = term_plan(module, "lectures", exclude=["Lectures/Week 02/02 Trees.pdf"]).jobs[0]
    assert [f.name for f in cut.sources] == ["01 Intro.pdf"] and cut.excluded == ["Lectures/Week 02/02 Trees.pdf"] and "Trees" not in cut.texts[0]
    with pytest.raises(ValueError, match="unknown grouping"):
        notes.build_plan(module, notes.parse_what("lectures"), None, None, {}, group="year")
    assert notes.build_plan(module, notes.parse_what("lectures"), None, {"group": "term"}, {}).jobs[0].kind == "category_notes"


def test_term_note_is_written_from_files_then_from_weekly_notes_when_they_are_current(module):
    args = ("CSCI.999", {}, module.parent, module.parent)
    f = Fake()
    assert notes_cli.run(*args, what="lectures", group="term", yes=True, provider=f, log=lambda *_: None) == 0
    out = module / "Notes" / "Lectures" / "Lectures - all weeks.md"
    text = out.read_text()
    assert "sources:\n  - Lectures/Week 01/01 Intro.pdf\n  - Lectures/Week 02/02 Trees.pdf\n" in text and "\nweek:" not in text
    assert len(f.calls) == 1 and "Intro slide text" in f.calls[0] and "Trees are graphs" in f.calls[0] and "Lectures, all weeks" in f.calls[0]
    assert not (module / "Notes" / "Lectures" / "Week 01.md").exists()
    assert term_plan(module, "lectures").jobs[0].status == "fresh"

    notes_cli.run(*args, what="lectures", yes=True, provider=Fake(), log=lambda *_: None)
    job = term_plan(module, "lectures", force=True).jobs[0]
    assert (job.via, job.note) == ("notes", "from 2 weekly notes") and "body (p.1)" in job.texts[0] and "Intro slide text" not in job.texts[0]
    assert "module: CSCI.999" not in job.texts[0]
    assert term_plan(module, "lectures").jobs[0].status == "fresh"

    wk1 = module / "Notes" / "Lectures" / "Week 01.md"
    wk1.write_text(wk1.read_text() + "\nMY OWN LINE\n")
    assert "MY OWN LINE" in term_plan(module, "lectures", force=True).jobs[0].texts[0]
    make_pdf(module / "Lectures" / "Week 02" / "02 Trees.pdf", ["Trees are graphs", "and a new slide"])
    job = term_plan(module, "lectures").jobs[0]
    assert (job.via, job.status) == ("files", "refresh") and "and a new slide" in job.texts[0]

    assert not any("all weeks" in i or "MY OWN LINE" not in i and "Week 1 lectures" in i for i in notes.guide_inputs(module, module / "Notes"))
    assert len(notes.guide_inputs(module, module / "Notes")) == 2


def test_term_note_too_long_for_one_request_is_written_in_parts_and_merged(module):
    cfg = {"notes": {"max_input_tokens": 1300}}
    for wk in (3, 4, 5):
        make_pdf(module / "Lectures" / f"Week {wk:02d}" / f"{wk:02d} Topic.pdf", ["\n".join(" ".join(f"t{wk}x{k}y{j}" for j in range(8)) for k in range(55))])
    job = notes.build_plan(module, notes.parse_what("lectures"), None, cfg["notes"], {}, group="term").jobs[0]
    n = len(job.texts)
    assert n > 1 and job.note == f"from 5 files: {n} parts + merge" and job.out_tokens == 8000 * (n + 1)
    f = Fake()
    assert notes_cli.run("CSCI.999", cfg, module.parent, module.parent, what="lectures", group="term", yes=True, provider=f, log=lambda *_: None) == 0
    assert len(f.calls) == n + 1 and "(part 1 of" in f.calls[0] and "Partial notes:" in f.calls[-1] and "=====" in f.calls[-1]
    assert (module / "Notes" / "Lectures" / "Lectures - all weeks.md").exists()


def test_tracker_links_a_file_to_its_weekly_note_before_the_term_note(module):
    from moodle_app.services import tracker
    args = ("CSCI.999", {}, module.parent, module.parent)
    notes_cli.run(*args, what="lectures", group="term", yes=True, provider=Fake(), log=lambda *_: None)
    ctx = _ctx(module.parent, {}, lambda *_: None)
    assert tracker.notes_by_source(ctx, module.name)["Lectures/Week 01/01 Intro.pdf"].endswith("Lectures - all weeks.md")
    notes_cli.run(*args, what="lectures", yes=True, provider=Fake(), log=lambda *_: None)
    assert tracker.notes_by_source(ctx, module.name)["Lectures/Week 01/01 Intro.pdf"].endswith("Week 01.md")


def test_a_forced_rewrite_of_a_current_note_keeps_the_old_text(module):
    args = ("CSCI.999", {}, module.parent, module.parent)
    notes_cli.run(*args, what="lectures", yes=True, provider=Fake(), log=lambda *_: None)
    wk1 = module / "Notes" / "Lectures" / "Week 01.md"
    first = wk1.read_text()
    assert notes_cli.run(*args, what="lectures", yes=True, force=True, provider=Fake(), log=lambda *_: None) == 0
    assert wk1.with_name("Week 01.md.bak").read_text() == first


def test_a_forced_rewrite_asks_the_model_again_instead_of_the_answer_cache(module, monkeypatch):
    import sys
    log = module.parent / "cli.jsonl"
    cfg = {"llm": {"provider": "cli", "command": [sys.executable, str(Path(__file__).resolve().parent.parent / "fake_cli.py")], "local": True,
                   "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "# Notes"}}}
    args = ("CSCI.999", cfg, module.parent, module.parent)
    notes_cli.run(*args, what="lectures", week=1, yes=True, log=lambda *_: None)
    (module / "Notes" / "Lectures" / "Week 01.md").unlink()
    notes_cli.run(*args, what="lectures", week=1, yes=True, log=lambda *_: None)
    assert len(log.read_text().splitlines()) == 1
    notes_cli.run(*args, what="lectures", week=1, yes=True, force=True, log=lambda *_: None)
    assert len(log.read_text().splitlines()) == 2


def test_each_note_file_is_reported_as_it_is_written(module):
    marks = []
    ctx = _ctx(module.parent, {}, lambda *_: None)
    ctx.item = lambda key, state, label=None: marks.append((key, state, label))
    assert notes_service.run_notes(ctx, "CSCI.999", yes=True, provider=Fake()) == 0
    waiting = [k for k, s, _ in marks if s == "waiting"]
    assert waiting and all(lbl for _, s, lbl in marks if s == "waiting")
    final = {}
    for k, s, _ in marks:
        final[k] = s
    assert set(final) == set(waiting) and set(final.values()) <= {"done", "same", "skipped"}
    assert "CSCI.999 Test Module/Notes/Study guide.md" in final and final["CSCI.999 Test Module/Notes/Study guide.md"] == "done"
    order = [s for k, s, _ in marks if k == waiting[0]]
    assert order[:2] == ["waiting", "active"]
    marks.clear()
    notes_service.run_notes(ctx, "CSCI.999", yes=True, provider=Fake())
    assert all(s != "done" for _, s, _ in marks)
