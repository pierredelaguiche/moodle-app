import io
import json

import pytest

from studyhall.moodle import site


def fake(sites):
    def opener(req, timeout=0):
        base = req.full_url.split("/lib/ajax/")[0]
        if base not in sites:
            raise OSError("no route")
        return io.BytesIO(json.dumps([{"error": False, "data": sites[base]}]).encode())
    return opener


LANC = {"https://modules.lancaster.ac.uk": {"sitename": "Moodle VLE", "httpswwwroot": "https://modules.lancaster.ac.uk", "typeoflogin": 2}}


@pytest.mark.parametrize("typed", ["https://portal.lancaster.ac.uk/portal/my-area/modules", "portal.lancaster.ac.uk", "Lancaster University", "lancaster  uni",
                                   "modules.lancaster.ac.uk/my/courses.php", " https://modules.lancaster.ac.uk/course/view.php?id=4 "])
def test_what_students_type_finds_the_lancaster_moodle(typed):
    r = site.find(typed, opener=fake(LANC))
    assert r["url"] == "https://modules.lancaster.ac.uk" and r["name"] == "Moodle VLE" and r["login"] == "browser"


def test_a_moodle_in_a_subfolder_keeps_its_path_and_the_site_root_wins():
    sites = {"https://www.uni.edu/moodle": {"sitename": "Uni", "wwwroot": "https://www.uni.edu/moodle/", "typeoflogin": 1}}
    r = site.find("www.uni.edu/moodle/my/", opener=fake(sites))
    assert r["url"] == "https://www.uni.edu/moodle" and r["login"] == "password"


def test_a_portal_is_resolved_by_guessing_the_usual_moodle_names():
    sites = {"https://moodle.uni.ac.uk": {"sitename": "Uni Moodle", "wwwroot": "https://moodle.uni.ac.uk"}}
    assert site.find("https://portal.uni.ac.uk/home", opener=fake(sites))["url"] == "https://moodle.uni.ac.uk"


def test_own_aliases_are_used_and_unknown_addresses_explain_themselves():
    sites = {"https://learn.x.org": {"sitename": "X", "wwwroot": "https://learn.x.org"}}
    assert site.find("intranet.x.org", aliases={"intranet.x.org": "https://learn.x.org"}, opener=fake(sites))["note"].startswith("Using learn.x.org")
    with pytest.raises(site.SiteError, match="student portal"):
        site.find("nothing.example.com", opener=fake({}))
    with pytest.raises(site.SiteError, match="full address"):
        site.find("oxford", opener=fake({}))
    with pytest.raises(site.SiteError, match="full address"):
        site.find("lancaster", opener=fake(LANC))
    assert "Lancaster University (United Kingdom)" in site.find("portal.lancaster.ac.uk", opener=fake(LANC))["note"]
    with pytest.raises(site.SiteError):
        site.find("   ", opener=fake({}))


def test_a_site_without_the_mobile_service_says_so():
    sites = {"https://m.x.org": {"sitename": "X", "wwwroot": "https://m.x.org", "enablemobilewebservice": 0}}
    with pytest.raises(site.SiteError, match="does not allow apps"):
        site.find("m.x.org", opener=fake(sites))
