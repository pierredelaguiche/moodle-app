
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from mock_moodle import TOKEN, MockMoodle
from moodle_app import config, db
from moodle_app.moodle.client import Moodle
from moodle_app.services.context import Ctx

PDF = b"%PDF-1.4 " + b"x" * 20000


def make_env(tmp_path, clock=None, cfg_extra=None):
    mock = MockMoodle().start()
    home, root = tmp_path / "home", tmp_path / "Y3"
    folder = root / "CSCI.999 Test Module"
    folder.mkdir(parents=True)
    home.mkdir()
    cfg = {"site_url": mock.base, "dest_root": str(root), **(cfg_extra or {})}
    (home / "config.json").write_text(json.dumps(cfg))
    s = config.load(home)
    conn = db.connect(s.db_path)
    db.migrate(conn)
    lines = []
    ctx = Ctx(s, conn, Moodle(mock.base, TOKEN), log=lines.append, clock=clock or (lambda: 1_800_000_000))
    return SimpleNamespace(mock=mock, root=root, folder=folder, ctx=ctx, conn=conn, settings=s, log=lines, home=home)


def close_env(env):
    env.conn.close()
    env.mock.stop()


def command(path, script):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        exe = path.with_name(path.name + ".cmd")
        exe.write_bytes(f'@"{sys.executable}" "{script}" %*\r\n'.encode())
    else:
        exe = path
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        exe.chmod(0o755)
    return str(exe)


def fake_command(path, out="", stdin_to=None, args_to=None, code=0, before=""):
    path = Path(path)
    lines = ["import os, sys", "data = sys.stdin.buffer.read()"]
    if stdin_to:
        lines.append(f"open({str(stdin_to)!r}, 'wb').write(data)")
    if args_to:
        lines.append(f"open({str(args_to)!r}, 'w', encoding='utf-8').write(' '.join(sys.argv[1:]) + '\\n')")
    if before:
        lines.append(before)
    if isinstance(out, Path):
        lines.append(f"sys.stdout.buffer.write(open({str(out)!r}, 'rb').read())")
    else:
        lines.append(f"sys.stdout.buffer.write({str(out).encode()!r})")
    lines += ["sys.stdout.flush()", f"sys.exit({code})"]
    script = path.with_name(path.name + "_fake.py")
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return command(path, script)


def fake_claude_bin(folder):
    command(Path(folder) / "claude", Path(__file__).resolve().parent / "fake_claude.py")
    return Path(folder)
