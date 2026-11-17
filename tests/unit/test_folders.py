"""The folder picker's backend (services/folders.py, GET /api/fs/dirs): folder names only, inside its roots only."""
import os

import pytest

from moodle_app import config
from moodle_app.services import folders
from test_web import req, web  # noqa: F401  (the fixture)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    root = tmp_path / "home"
    for d in ("Uni Lancaster Leipzig/Y1", "Uni Lancaster Leipzig/Y2", "b", ".hidden"):
        (root / d).mkdir(parents=True)
    (root / "file.txt").write_text("not a folder")
    (tmp_path / "outside").mkdir()
    (root / "link").symlink_to(tmp_path / "outside")
    monkeypatch.setenv("MOODLE_APP_BROWSE_ROOTS", str(root))
    return root


def test_lists_folders_only_and_never_leaves_its_roots(tree, tmp_path):
    assert folders.browse() == {"path": None, "parent": None, "host": None, "dirs": [{"name": str(tree), "path": str(tree)}], "truncated": False}
    top = folders.browse(str(tree))
    assert [d["name"] for d in top["dirs"]] == ["b", "Uni Lancaster Leipzig"]       # no files, no hidden folders, no links; natural case order
    assert top["host"] is None                                                         # outside Docker the path is the real one
    assert top["parent"] is None                                                       # a root: nothing above it to go to
    inner = folders.browse(str(tree / "Uni Lancaster Leipzig"))
    assert [d["name"] for d in inner["dirs"]] == ["Y1", "Y2"] and inner["parent"] == str(tree)
    for bad in (str(tmp_path / "outside"), str(tree / "link"), str(tree / ".." / ".."), "relative/path", str(tree / "file.txt"), str(tree / "nope")):
        with pytest.raises(ValueError):
            folders.browse(bad)


def test_roots_by_where_the_app_runs(tmp_path, monkeypatch):
    monkeypatch.delenv("MOODLE_APP_BROWSE_ROOTS", raising=False)
    monkeypatch.delenv("MOODLE_APP_CONTAINER", raising=False)
    assert folders.roots()[0] == __import__("pathlib").Path.home().resolve()
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")                                   # Docker: only the mounted folders (absent here)
    assert all(str(r) in ("/study", "/projects") for r in folders.roots())
    monkeypatch.setenv("MOODLE_APP_BROWSE_ROOTS", os.pathsep.join([str(tmp_path), str(tmp_path / "missing")]))
    assert folders.roots() == [tmp_path.resolve()]                                    # the override wins; missing roots are dropped


def test_the_picker_endpoint_needs_the_token(web, tree):
    assert req(web, "/api/fs/dirs", method="GET", token=False)[0] == 403
    s, r = req(web, "/api/fs/dirs?path=" + __import__("urllib.parse").parse.quote(str(tree)), method="GET")
    assert s == 200 and "Uni Lancaster Leipzig" in [d["name"] for d in r["dirs"]]
    assert req(web, "/api/fs/dirs?path=/etc", method="GET")[0] == 400


def test_a_host_path_typed_into_the_docker_version_says_what_to_do(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    s = config.load(home)
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")
    with pytest.raises(ValueError, match="sees your study folder as /study.*STUDY_DIR in .env"):
        config.update(s, {"dest_root": "/Users/pierre/Desktop/Work/Uni Lancaster Leipzig"})
    monkeypatch.delenv("MOODLE_APP_CONTAINER")
    with pytest.raises(ValueError, match="that folder does not exist"):
        config.update(s, {"dest_root": str(tmp_path / "nope")})


def test_in_docker_the_picker_names_the_folders_on_your_computer(tmp_path, monkeypatch):
    study = tmp_path / "study"
    (study / "Y1").mkdir(parents=True)
    monkeypatch.setattr(folders, "roots", lambda: [study.resolve()])
    monkeypatch.setattr(folders, "_hosts", lambda: {study.resolve(): "/Users/pierre/Desktop/Work/Uni Lancaster Leipzig"})
    top = folders.browse()
    assert top["dirs"] == [{"name": "Uni Lancaster Leipzig (" + study.name + ")", "path": str(study.resolve())}]
    inner = folders.browse(str(study / "Y1"))
    assert inner["host"] == "/Users/pierre/Desktop/Work/Uni Lancaster Leipzig/Y1" and folders.browse(str(study))["host"].endswith("Leipzig")
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")
    monkeypatch.setenv("MOODLE_APP_STUDY_HOST", "/Users/pierre/S")
    monkeypatch.undo()                                                            # the real _hosts reads the environment
    monkeypatch.setenv("MOODLE_APP_CONTAINER", "1")
    monkeypatch.setenv("MOODLE_APP_STUDY_HOST", "/Users/pierre/S")
    assert folders._hosts() == {__import__("pathlib").Path("/study").resolve(): "/Users/pierre/S"}
    monkeypatch.delenv("MOODLE_APP_CONTAINER")
    assert folders._hosts() == {}                                                 # outside Docker paths are already the real ones
