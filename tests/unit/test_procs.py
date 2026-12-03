import subprocess
import sys
import time

import pytest

from helpers import command
from moodle_app.host import procs

GRANDCHILD = "import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\nprint('started', flush=True)\ntime.sleep(60)\n"


def test_a_timeout_ends_the_whole_tree_and_returns_promptly(tmp_path):
    script = tmp_path / "tree.py"
    script.write_text(GRANDCHILD)
    exe = command(tmp_path / "tree", script)
    t0 = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        procs.run([exe], input="", timeout=1.5, text=True)
    assert time.time() - t0 < 20


def test_end_tree_lets_a_reader_finish(tmp_path):
    script = tmp_path / "tree.py"
    script.write_text(GRANDCHILD)
    proc = subprocess.Popen([command(tmp_path / "tree", script)], stdout=subprocess.PIPE, text=True, **procs.GROUP)
    assert proc.stdout.readline().strip() == "started"
    t0 = time.time()
    procs.end_tree(proc)
    proc.stdout.read()
    proc.wait(timeout=20)
    assert time.time() - t0 < 20
    assert procs.run([sys.executable, "-c", "print('ok')"], text=True).stdout.strip() == "ok"
