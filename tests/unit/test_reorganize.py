import pytest

from moodle_app import config, db
from moodle_app.services.context import Ctx
from moodle_app.services.layout import Layout
from moodle_app.services import reorganize


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "study"
    (root / "Messy").mkdir(parents=True)
    home = tmp_path / "app"
    home.mkdir()
    settings = config.Settings(home=home, dest_root=root)
    settings.organization = {**settings.organization, "layout": "week_only"}
    conn = db.connect(home / "app.db")
    db.migrate(conn)
    value = Ctx(settings, conn)
    value.courses.upsert({"id": 7, "shortname": "MSY", "fullname": "Messy Module", "startdate": 0, "enddate": 0}, "Messy", True, 1)
    yield value
    conn.close()


def put(ctx, rel, text="x"):
    p = ctx.root / "Messy" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def rows(plan):
    return {r["now"].split("/", 1)[1]: r for r in plan["moves"]}


def test_a_messy_module_gets_week_folders_from_names_and_leaves_the_rest(ctx):
    put(ctx, "random/week3 lecture.pdf")
    put(ctx, "Week_2_lab.txt")
    put(ctx, "stuff/notes on things.docx")
    put(ctx, ".hidden")
    put(ctx, "_old_versions/week1.pdf")
    plan = reorganize.plan(ctx, 7)
    r = rows(plan)
    assert r["random/week3 lecture.pdf"]["to"] == "Messy/Week 03/week3 lecture.pdf"
    assert r["Week_2_lab.txt"]["to"] == "Messy/Week 02/Week_2_lab.txt"
    assert r["stuff/notes on things.docx"]["placed"] is False and r["stuff/notes on things.docx"]["checked"] is False
    assert plan["unplaced"] == 1 and "_old_versions/week1.pdf" not in r and ".hidden" not in r
    assert plan["empty"] == ["Messy/random"]


def test_apply_moves_own_files_removes_emptied_folders_and_undo_restores_them(ctx):
    put(ctx, "random/week3 lecture.pdf", "slides")
    plan = reorganize.plan(ctx, 7)
    layout = Layout(ctx)
    done = reorganize.apply(ctx, {"course_id": 7, "folders": plan["folders"], "moves": plan["moves"], "empty": plan["empty"]}, layout)
    assert (ctx.root / "Messy/Week 03/week3 lecture.pdf").read_text() == "slides"
    assert done["removed"] == ["Messy/random"] and not (ctx.root / "Messy/random").exists()
    layout.undo(done["moved"], done["created"])
    assert (ctx.root / "Messy/random/week3 lecture.pdf").read_text() == "slides"
    assert not (ctx.root / "Messy/Week 03").exists()


def test_name_styles_rename_files_and_folders_and_collisions_stay_unchecked(ctx):
    ctx.settings.organization = {**ctx.settings.organization, "layout": "existing", "file_style": "snake", "folder_style": "title"}
    put(ctx, "lab work/Lab Sheet.pdf")
    put(ctx, "lab work/lab_sheet.pdf")
    plan = reorganize.plan(ctx, 7)
    assert [(f["from"], f["to"]) for f in plan["folders"]] == [("Messy/lab work", "Messy/Lab Work")]
    r = rows(plan)
    assert r["lab work/Lab Sheet.pdf"]["to"] == "Messy/Lab Work/lab_sheet.pdf"
    assert r["lab work/Lab Sheet.pdf"]["collision"] and not r["lab work/Lab Sheet.pdf"]["checked"]


def test_options_override_layout_and_can_skip_own_files(ctx):
    ctx.settings.organization = {**ctx.settings.organization, "categories": {"Quizzes": ["quiz"]}}
    put(ctx, "week4-quiz.pdf")
    assert rows(reorganize.plan(ctx, 7, {"layout": "category_week"}))["week4-quiz.pdf"]["to"] == "Messy/Quizzes/Week 04/week4-quiz.pdf"
    assert reorganize.plan(ctx, 7, {"mine": False})["moves"] == []
    with pytest.raises(ValueError):
        reorganize.plan(ctx, 7, {"layout": "nonsense"})


def test_apply_refuses_paths_outside_the_module_and_stale_plans(ctx):
    put(ctx, "week3.pdf")
    plan = reorganize.plan(ctx, 7)
    move = dict(plan["moves"][0])
    with pytest.raises(ValueError, match="inside the module"):
        reorganize.apply(ctx, {"course_id": 7, "moves": [{**move, "to": "Elsewhere/week3.pdf"}]}, Layout(ctx))
    with pytest.raises(ValueError, match="fresh plan"):
        reorganize.apply(ctx, {"course_id": 7, "moves": [{**move, "from": "Messy/gone.pdf"}]}, Layout(ctx))
    with pytest.raises(ValueError, match="valid name"):
        reorganize.apply(ctx, {"course_id": 7, "moves": [{**move, "to": "Messy/a:b/week3.pdf"}]}, Layout(ctx))


class FakeResult:
    def __init__(self, text):
        self.text = text


class FakeProvider:
    limits = None

    def __init__(self, text):
        self.text, self.prompts = text, []

    def limit_problem(self):
        return None

    def complete(self, system, prompt, max_tokens):
        self.prompts.append(prompt)
        return FakeResult(self.text)


class FakeAI:
    def __init__(self, text):
        self.p = FakeProvider(text)

    def provider(self, task=None, cached=True):
        return self.p

    def _save(self, limits):
        pass

    @staticmethod
    def describe(p, task=None):
        return {"model": "fake"}


def test_model_suggestions_are_checked_and_only_cover_unplaced_files(ctx):
    put(ctx, "stuff/notes on things.docx")
    put(ctx, "stuff/reading list.pdf")
    put(ctx, "week2.pdf")
    plan = reorganize.plan(ctx, 7)
    asked = [r["from"] for r in plan["moves"] if not r["placed"]]
    ai = FakeAI('Sure: {"stuff/notes on things.docx": "Notes/notes on things.docx", "stuff/reading list.pdf": "../escape.pdf", '
                '"week2.pdf": "Week 09/week2.pdf"}')
    out = reorganize.suggest(ctx, ai, 7, asked + ["Messy/week2.pdf"])
    assert out["paths"] == {"Messy/stuff/notes on things.docx": "Messy/Notes/notes on things.docx"}
    assert "Week 02" in ai.p.prompts[0] and "week2.pdf" not in ai.p.prompts[0].split("Files to place:")[1]


def test_a_selected_folder_limits_the_plan_and_paths_cover_several_modules(ctx):
    (ctx.root / "Other").mkdir()
    ctx.courses.upsert({"id": 8, "shortname": "OTH", "fullname": "Other Module", "startdate": 0, "enddate": 0}, "Other", True, 1)
    put(ctx, "random/week3 lecture.pdf")
    put(ctx, "keep/week5.pdf")
    (ctx.root / "Other/week1 notes.txt").write_text("x")
    scoped = reorganize.plan(ctx, 7, None, ["Messy/random"])
    assert [r["now"] for r in scoped["moves"]] == ["Messy/random/week3 lecture.pdf"] and scoped["empty"] == ["Messy/random"]
    assert reorganize.plan(ctx, 7, None, ["Messy"])["scope"] == []
    with pytest.raises(ValueError):
        reorganize.plan(ctx, 7, None, ["Other"])
    every = reorganize.plan_paths(ctx, [])
    assert [p["folder"] for p in every["plans"]] == ["Messy", "Other"]
    picked = reorganize.plan_paths(ctx, ["Messy/keep", "Loose"])
    assert [p["folder"] for p in picked["plans"]] == ["Messy"] and picked["outside"] == ["Loose"]
    assert [r["now"] for r in picked["plans"][0]["moves"]] == ["Messy/keep/week5.pdf"]
    assert [p["folder"] for p in reorganize.plan_paths(ctx, [""])["plans"]] == ["Messy", "Other"]


def test_apply_all_moves_every_module_and_rolls_back_when_one_fails(ctx):
    (ctx.root / "Other").mkdir()
    ctx.courses.upsert({"id": 8, "shortname": "OTH", "fullname": "Other Module", "startdate": 0, "enddate": 0}, "Other", True, 1)
    put(ctx, "week3.pdf", "a")
    (ctx.root / "Other/week1.txt").write_text("b")
    plans = reorganize.plan_paths(ctx, [])["plans"]
    body = [{"course_id": p["course_id"], "scope": p["scope"], "folders": p["folders"], "moves": p["moves"], "empty": p["empty"]} for p in plans]
    bad = [body[0], {**body[1], "moves": [{**body[1]["moves"][0], "to": "Elsewhere/x.txt"}]}]
    with pytest.raises(ValueError):
        reorganize.apply_all(ctx, {"plans": bad}, Layout(ctx))
    assert (ctx.root / "Messy/week3.pdf").exists() and not (ctx.root / "Messy/Week 03").exists()
    done = reorganize.apply_all(ctx, {"plans": body}, Layout(ctx))
    assert (ctx.root / "Messy/Week 03/week3.pdf").read_text() == "a" and (ctx.root / "Other/Week 01/week1.txt").read_text() == "b"
    assert len(done["moved"]) == 2


def test_apply_also_moves_a_file_the_plan_left_alone(ctx):
    put(ctx, "Week 01/notes.txt", "n")
    plan = reorganize.plan(ctx, 7)
    assert plan["moves"] == []
    reorganize.apply(ctx, {"course_id": 7, "moves": [{"from": "Messy/Week 01/notes.txt", "to": "Messy/Mine/notes.txt"}]}, Layout(ctx))
    assert (ctx.root / "Messy/Mine/notes.txt").read_text() == "n"
