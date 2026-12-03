import os
from pathlib import Path

import pytest

from moodle_app.llm import providers


@pytest.fixture(autouse=True)
def no_installed_claude(monkeypatch):
    names = ("claude", "claude.exe", "claude.cmd")
    path = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d and not any((Path(d) / n).exists() for n in names)]
    monkeypatch.setenv("PATH", os.pathsep.join(path))
    monkeypatch.setattr(providers, "CLI_DIRS", ())
