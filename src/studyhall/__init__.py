
import os as _os

__version__ = "2.0.0b1"

for _k, _v in list(_os.environ.items()):
    if _k.startswith("MOODLE_APP_"):
        _os.environ.setdefault("STUDYHALL_" + _k[len("MOODLE_APP_"):], _v)
