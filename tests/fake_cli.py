
import json
import os
import sys

args = sys.argv[1:]
stdin = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
if os.environ.get("FAKE_CLI_LOG"):
    with open(os.environ["FAKE_CLI_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"args": args, "stdin": stdin, "cwd": os.getcwd()}) + "\n")
mode = os.environ.get("FAKE_CLI_MODE", "ok")
if mode == "fail":
    sys.stderr.write("fake-cli: not signed in\n")
    sys.exit(3)
if mode != "empty":
    print("\x1b[32m" + os.environ.get("FAKE_CLI_ANSWER", "ready") + "\x1b[0m")
