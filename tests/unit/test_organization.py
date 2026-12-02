import pytest

from moodle_app import config, db
from moodle_app.domain.organization import destination, infer_layout, matching_rule
from moodle_app.moodle.fetch import FileItem
from moodle_app.services.context import Ctx
from moodle_app.services.files import FileService
from moodle_app.services.layout import Layout
from moodle_app.services import organization


def test_layout_inference_uses_existing_structure_before_moodle_names(tmp_path):
    course = tmp_path / "Course"
    (course / "Lectures" / "Week 2").mkdir(parents=True)
    assert infer_layout(["Week 1", "Week 2"], list(course.iterdir())) == "category_week"
    (course / "Week 1" / "Lectures").mkdir(parents=True)
    assert infer_layout(["Week 1", "Week 2"], list(course.iterdir())) == "week_category"
    assert infer_layout(["Topic A", "Topic B"], []) == "moodle"
    assert infer_layout([], []) == "flat"


def test_week_and_category_destinations_keep_conservative_fallbacks():
    assert destination("C/Module", "week_category", "Lectures", 3, 3, "Week 3", "resource") == \
        "C/Module/Week 03/Lectures"
    assert destination("C/Module", "category_week", None, None, 0, "", "resource") == "C/Module/Unsorted"
    assert destination("C/Module", "flat", None, None, 0, "", "resource") == "C/Module"


def test_rule_matching_uses_readable_globs_and_first_match():
    rules = [
        {"section": "week 3", "category": "Workshops"},
        {"filename": "*slides*.pdf", "category": "Lectures"},
    ]
    assert matching_rule(rules, "Week 3", "resource", "slides.pdf") is rules[0]
    assert matching_rule(rules[1:], "Topic A", "resource", "Lecture slides.pdf") is rules[1]
    assert matching_rule(rules, "Topic A", "resource", "lecture.txt") is None


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "study"
    root.mkdir()
    home = tmp_path / "app"
    home.mkdir()
    course_path = root / "Course Without a Module Code"
    course_path.mkdir()
    settings = config.Settings(home=home, dest_root=root)
    conn = db.connect(home / "app.db")
    db.migrate(conn)
    value = Ctx(settings, conn)
    value.courses.upsert({"id": 5, "shortname": "OddCourse", "fullname": "Course Without a Module Code",
                          "startdate": 0, "enddate": 0}, course_path.name, True, 1)
    yield value
    conn.close()


def item(cmid, section, activity, filename, modname="resource"):
    return FileItem(5, cmid, modname, activity, section[0], section[1], "/", filename, 4, 1,
                    f"https://example.invalid/{filename}")


def test_auto_allocates_week_then_category_for_mixed_weekly_content(ctx):
    sections = [{"section_no": 1, "name": "Week 1"}, {"section_no": 2, "name": "Week 2"}]
    activities = [
        {"cmid": 11, "section_no": 1, "modname": "resource", "name": "Lecture slides"},
        {"cmid": 21, "section_no": 2, "modname": "assign", "name": "Workshop exercises"},
    ]
    ctx.structure.replace_course(5, sections, activities, 1)
    rows = [
        item(11, (1, "Week 1"), "Lecture slides", "slides.pdf"),
        item(21, (2, "Week 2"), "Workshop exercises", "sheet.pdf", "assign"),
    ]
    plan = organization.allocation(ctx, ctx.courses.get(5), rows)
    assert plan[rows[0].key][0] == "Course Without a Module Code/Lectures"
    assert plan[rows[1].key][0] == "Course Without a Module Code/Workshops"
    course = next(row for row in organization.read(ctx)["courses"] if row["id"] == 5)
    assert course["suggestion"] in ("week_only", "week_category") and course["selected"] == "category"
    organization.save(ctx, {"layout": "week_category"}, 5)
    plan = organization.allocation(ctx, ctx.courses.get(5), rows)
    assert plan[rows[0].key][0] == "Course Without a Module Code/Week 01/Lectures"
    assert plan[rows[1].key][0] == "Course Without a Module Code/Week 02/Workshops"


def test_nonstandard_course_uses_moodle_structure_and_explicit_targets_win(ctx):
    ctx.structure.replace_course(5, [{"section_no": 4, "name": "Case Studies"}],
                                 [{"cmid": 41, "section_no": 4, "modname": "resource", "name": "Resource"}], 1)
    new = item(41, (4, "Case Studies"), "Resource", "unusual handout.pdf")
    FileService(ctx).reconcile(ctx.courses.get(5), [new])
    assert ctx.pending[new.key].dest == ctx.root / "Course Without a Module Code/Other/unusual handout.pdf"
    course = next(row for row in organization.read(ctx)["courses"] if row["id"] == 5)
    assert course["suggestion"] == "moodle"
    organization.save(ctx, {"layout": course["suggestion"]}, 5)
    FileService(ctx).reconcile(ctx.courses.get(5), [new])
    assert ctx.pending[new.key].dest == ctx.root / "Course Without a Module Code/Case Studies/Resources/unusual handout.pdf"

    ctx.targets.set(new.key, "Course Without a Module Code/Professor's folder")
    FileService(ctx).reconcile(ctx.courses.get(5), [new])
    assert ctx.pending[new.key].fixed
    assert ctx.pending[new.key].dest == ctx.root / "Course Without a Module Code/Professor's folder/unusual handout.pdf"


def test_tracked_move_preview_apply_and_undo_preserve_records(ctx):
    course = ctx.courses.get(5)
    old = "Course Without a Module Code/Week 01/Lecture.pdf"
    source = ctx.root / old
    source.parent.mkdir()
    source.write_bytes(b"lecture")
    with ctx.conn:
        ctx.files.put(db.repos.FileRec("5:11:/Lecture.pdf", 5, "downloaded", old, 11, 1, "Week 1", "Lecture",
                                      "Lecture.pdf", False, 7, 1, 7, None, None, 1, 1))
    ctx.structure.replace_course(5, [{"section_no": 1, "name": "Week 1"}],
                                 [{"cmid": 11, "section_no": 1, "modname": "resource", "name": "Lecture"}], 1)
    ctx.settings.organization["layout"] = "flat"
    plan = organization.preview(ctx, 5)
    assert plan["moves"][0]["from"] == old
    assert plan["moves"][0]["to"] == "Course Without a Module Code/Lecture.pdf"
    layout = Layout(ctx)
    result = organization.apply(ctx, 5, plan["moves"], layout)
    assert (ctx.root / plan["moves"][0]["to"]).is_file()
    assert ctx.files.get("5:11:/Lecture.pdf").rel_path == plan["moves"][0]["to"]
    undone = layout.undo(result["moved"], result["created"])
    assert undone["restored"] == [old]
    assert source.is_file()
    assert ctx.files.get("5:11:/Lecture.pdf").rel_path == old


def test_manual_folder_move_keeps_targets_notes_and_explicit_destinations_in_sync(ctx):
    base = "Course Without a Module Code/Custom"
    source = ctx.root / base
    source.mkdir()
    (source / "Lecture.pdf").write_bytes(b"lecture")
    key = "5:11:/Lecture.pdf"
    pending_key = "5:12:/Worksheet.pdf"
    with ctx.conn:
        ctx.files.put(db.repos.FileRec(key, 5, "downloaded", f"{base}/Lecture.pdf", 11, 1, "Week 1",
                                      "Lecture", "Lecture.pdf", False, 7, 1, 7, None, None, 1, 1))
        ctx.files.put(db.repos.FileRec(pending_key, 5, "pending", f"{base}/Worksheet.pdf", 12, 1, "Week 1",
                                      "Workshop", "Worksheet.pdf", False, 7, 1, 7, None, None, 1, 1))
        ctx.destinations.set(key, base)
        ctx.targets.set(pending_key, base)
        ctx.notes_manifest.put(f"{base}/Notes.md", "input", "v1", "content", "now")

    layout = Layout(ctx)
    moved = layout.move([base], "Course Without a Module Code/Reviewed")
    new = "Course Without a Module Code/Reviewed/Custom"
    assert ctx.files.get(key).rel_path == f"{new}/Lecture.pdf"
    assert ctx.destinations.all()[key] == new
    assert ctx.targets.all()[pending_key] == new
    assert f"{new}/Notes.md" in ctx.notes_manifest.all()

    undone = layout.undo(moved["moved"], moved["created"])
    assert undone["restored"] == [base]
    assert ctx.files.get(key).rel_path == f"{base}/Lecture.pdf"
    assert ctx.destinations.all()[key] == base
    assert ctx.targets.all()[pending_key] == base
    assert f"{base}/Notes.md" in ctx.notes_manifest.all()


def test_preview_flags_duplicate_filenames_even_when_targets_do_not_exist(ctx):
    folder = ctx.root / "Course Without a Module Code"
    paths = ["Week 01/Lecture.pdf", "Week 02/Lecture.pdf"]
    with ctx.conn:
        for index, path in enumerate(paths, 1):
            source = folder / path
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(f"lecture {index}".encode())
            key = f"5:{index}:/Lecture.pdf"
            ctx.files.put(db.repos.FileRec(key, 5, "downloaded", f"{folder.name}/{path}", index, index,
                                           f"Week {index}", "Lecture", "Lecture.pdf", False, 7, 1, 7,
                                           None, None, 1, 1))
    ctx.settings.organization["layout"] = "flat"
    plan = organization.preview(ctx, 5)
    assert len(plan["moves"]) == 2
    assert all(row["collision"] for row in plan["moves"])
    assert plan["conflicts"] == 2


def test_organization_apply_refuses_collisions_and_untracked_sources(ctx):
    course = ctx.courses.get(5)
    folder = ctx.root / course["folder_rel"]
    (folder / "Week 01").mkdir()
    source = folder / "Week 01" / "Lecture.pdf"
    source.write_bytes(b"lecture")
    (folder / "Lecture.pdf").write_bytes(b"other")
    with ctx.conn:
        ctx.files.put(db.repos.FileRec("5:11:/Lecture.pdf", 5, "downloaded",
                                      f"{course['folder_rel']}/Week 01/Lecture.pdf",
                                      11, 1, "Week 1", "Lecture", "Lecture.pdf", False, 7, 1, 7, None, None, 1, 1))
    ctx.settings.organization["layout"] = "flat"
    plan = organization.preview(ctx, 5)
    assert plan["moves"][0]["collision"]
    with pytest.raises(ValueError, match="destination already exists"):
        organization.apply(ctx, 5, plan["moves"], Layout(ctx))


def test_keep_existing_structure_never_adds_category_or_week_folders(ctx):
    rows = [item(11, (1, "Week 1"), "Lecture slides", "slides.pdf")]
    ctx.structure.replace_course(5, [{"section_no": 1, "name": "Week 1"}],
                                 [{"cmid": 11, "section_no": 1, "modname": "resource", "name": "Lecture slides"}], 1)
    organization.save(ctx, {"layout": "existing"}, 5)
    assert organization.allocation(ctx, ctx.courses.get(5), rows)[rows[0].key][0] == "Course Without a Module Code"
    (ctx.root / "Course Without a Module Code" / "Week 01").mkdir()
    assert organization.allocation(ctx, ctx.courses.get(5), rows)[rows[0].key][0] == "Course Without a Module Code/Week 01"


@pytest.mark.parametrize("style,folder,file", [
    ("keep", "Week 03 - Intro", "lectureNotes_part2 v1.0.PDF"),
    ("title", "Week 03 Intro", "Lecture Notes Part2 V1.0.pdf"),
    ("snake", "week_03_intro", "lecture_notes_part2_v1.0.pdf"),
    ("snake_title", "Week_03_Intro", "Lecture_Notes_Part2_V1.0.pdf"),
    ("kebab", "week-03-intro", "lecture-notes-part2-v1.0.pdf"),
    ("pascal", "Week03Intro", "LectureNotesPart2V1.0.pdf"),
    ("camel", "week03Intro", "lectureNotesPart2V1.0.pdf"),
])
def test_name_styles_format_folders_and_keep_file_extensions(style, folder, file):
    from moodle_app.domain.naming import format_name
    assert format_name("Week 03 - Intro", style) == folder
    assert format_name("lectureNotes_part2 v1.0.PDF", style, is_file=True) == file
    assert format_name("_old_versions", style) == "_old_versions"


def _downloaded(ctx, rel, cmid, name):
    path = ctx.root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(name.encode())
    with ctx.conn:
        ctx.files.put(db.repos.FileRec(f"5:{cmid}:/{name}", 5, "downloaded", rel, cmid, 1, "Week 1", name,
                                      name, False, len(name), 1, len(name), None, None, 1, 1))


def test_organize_all_renames_folders_and_files_in_one_undoable_step(ctx):
    _downloaded(ctx, "Course Without a Module Code/Lecture Slides/Week 1 Intro.pdf", 11, "Week 1 Intro.pdf")
    _downloaded(ctx, "Course Without a Module Code/Lecture Slides/More Notes.pdf", 12, "More Notes.pdf")
    (ctx.root / "Course Without a Module Code/Notes").mkdir()
    ctx.settings.organization.update({"layout": "existing", "folder_style": "snake", "file_style": "kebab"})
    preview = organization.preview_all(ctx)
    assert preview["folders"] == 1 and preview["files"] == 2 and preview["conflicts"] == 0
    plan = preview["plans"][0]
    assert plan["folders"][0]["to"] == "Course Without a Module Code/lecture_slides"
    assert {m["to"] for m in plan["moves"]} == {"Course Without a Module Code/lecture_slides/week-1-intro.pdf",
                                                 "Course Without a Module Code/lecture_slides/more-notes.pdf"}
    body = [{"course_id": 5, "folders": [{"from": r["from"], "to": r["to"]} for r in plan["folders"]], "moves": plan["moves"]}]
    layout = Layout(ctx)
    result = organization.apply_all(ctx, body, layout)
    course = ctx.root / "Course Without a Module Code"
    assert sorted(p.name for p in course.iterdir()) == ["Notes", "lecture_slides"]
    assert sorted(p.name for p in (course / "lecture_slides").iterdir()) == ["more-notes.pdf", "week-1-intro.pdf"]
    assert ctx.files.get("5:11:/Week 1 Intro.pdf").rel_path == "Course Without a Module Code/lecture_slides/week-1-intro.pdf"
    layout.undo(result["moved"], result["created"])
    assert sorted(p.name for p in (course / "Lecture Slides").iterdir()) == ["More Notes.pdf", "Week 1 Intro.pdf"]
    assert ctx.files.get("5:11:/Week 1 Intro.pdf").rel_path == "Course Without a Module Code/Lecture Slides/Week 1 Intro.pdf"
    assert organization.preview_all(ctx)["files"] == 2


def test_case_only_renames_work_and_stale_previews_are_refused(ctx):
    _downloaded(ctx, "Course Without a Module Code/Lectures/Slides.pdf", 11, "Slides.pdf")
    ctx.settings.organization.update({"layout": "existing", "folder_style": "lower", "file_style": "lower"})
    plan = organization.preview(ctx, 5)
    assert plan["conflicts"] == 0 and plan["moves"][0]["to"] == "Course Without a Module Code/lectures/slides.pdf"
    stale = [{"from": "Course Without a Module Code/Other", "to": "Course Without a Module Code/other"}]
    with pytest.raises(ValueError, match="fresh preview"):
        organization.apply(ctx, 5, plan["moves"], Layout(ctx), stale)
    organization.apply(ctx, 5, plan["moves"], Layout(ctx), [{"from": r["from"], "to": r["to"]} for r in plan["folders"]])
    course = ctx.root / "Course Without a Module Code"
    assert [p.name for p in course.iterdir()] == ["lectures"]
    assert [p.name for p in (course / "lectures").iterdir()] == ["slides.pdf"]


def test_new_downloads_follow_name_styles_and_reuse_existing_folders(ctx):
    (ctx.root / "Course Without a Module Code/Lectures").mkdir()
    ctx.structure.replace_course(5, [{"section_no": 1, "name": "Week 1"}],
                                 [{"cmid": 11, "section_no": 1, "modname": "resource", "name": "Lecture slides"},
                                  {"cmid": 12, "section_no": 1, "modname": "resource", "name": "Workshop sheet"}], 1)
    ctx.settings.organization.update({"folder_style": "snake", "file_style": "pascal"})
    lecture = item(11, (1, "Week 1"), "Lecture slides", "intro lecture.pdf")
    sheet = item(12, (1, "Week 1"), "Workshop sheet", "sheet one.pdf")
    FileService(ctx).reconcile(ctx.courses.get(5), [lecture, sheet])
    assert ctx.pending[lecture.key].dest == ctx.root / "Course Without a Module Code/Lectures/IntroLecture.pdf"
    assert ctx.pending[sheet.key].dest == ctx.root / "Course Without a Module Code/workshops/SheetOne.pdf"


def test_saved_category_list_is_used_as_is_so_renames_and_removals_stick(ctx):
    cats = dict(ctx.settings.categories)
    assert "Lectures" in cats and "Exams" in cats
    cats["Talks"] = cats.pop("Lectures")
    del cats["Exams"]
    organization.save(ctx, {"categories": cats, "rules": []})
    fresh = config.load(ctx.settings.home).categories
    assert "Talks" in fresh and "Lectures" not in fresh and "Exams" not in fresh
    assert "Lectures" in config.load(ctx.settings.home.parent / "other").categories


def test_presets_only_name_known_fields_with_valid_values(tmp_path):
    fields = {f["key"]: f for f in config.editable(config.load(tmp_path))["fields"]}
    presets = config.editable(config.load(tmp_path))["presets"]
    assert len(presets) >= 5
    for p in presets:
        assert p["name"] and len(p["help"]) <= 110
        for key, value in p["changes"].items():
            f = fields[key]
            if f["kind"] == "choice":
                assert value in [o[0] for o in f["options"]], (p["name"], key)
            if f["kind"] == "int":
                assert f.get("min", value) <= value <= f.get("max", value), (p["name"], key)


def test_existing_week_folders_are_renamed_to_the_week_naming(ctx):
    _downloaded(ctx, "Course Without a Module Code/week_1/slides.pdf", 11, "slides.pdf")
    ctx.settings.organization.update({"layout": "week_only", "week_naming": "Week NN"})
    plan = organization.preview(ctx, 5)
    assert [(r["from"].rsplit("/", 1)[-1], r["to"].rsplit("/", 1)[-1]) for r in plan["folders"]] == [("week_1", "Week 01")]
    assert plan["moves"] == [] or all(m["to"].startswith("Course Without a Module Code/Week 01/") for m in plan["moves"])
    organization.apply(ctx, 5, plan["moves"], Layout(ctx), [{"from": r["from"], "to": r["to"]} for r in plan["folders"]])
    course = ctx.root / "Course Without a Module Code"
    assert [p.name for p in course.iterdir()] == ["Week 01"] and (course / "Week 01/slides.pdf").is_file()
    ctx.settings.organization.update({"layout": "existing"})
    assert organization.preview(ctx, 5)["folders"] == []
