"""The Chat page's two engines (Claude Code, Model chat), the `chat.engine` setting, the stored Claude token and *Test Claude Code*.
The model is tests/fake_cli.py and the `claude` command tests/fake_claude.py; nothing leaves this computer."""
import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest

from moodle_app.services.chat import Chat, ChatError
from test_chat import claude, runs, wait  # noqa: F401  (fixtures/helpers)
from test_web import req, web  # noqa: F401

FAKE_CLI = [sys.executable, str(Path(__file__).resolve().parent.parent / "fake_cli.py")]
pytestmark = pytest.mark.skipif(os.name == "nt", reason="the fake command is a shell script")


@pytest.fixture
def model(web, tmp_path):
    """A study-folder note, a local fake model for the `chat` task, and a Chat service wired to the app's AI."""
    log = tmp_path / "cli.jsonl"
    web.ctx.settings.llm = {"provider": "cli", "command": FAKE_CLI, "model": "qwen3", "local": True,
                            "env": {"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "It says 42."}}
    mod = req(web, "/api/ai/state", {}, page="ai")[1]["modules"][0]
    note = web.ctx.root / mod / "Notes" / "week1.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("The answer is 42.")
    chat = Chat(web.ctx, web.app.lock, ai=web.app.ai)
    web.app._chat = chat
    return chat, mod, f"{mod}/Notes/week1.md", log


def test_default_engine_follows_the_setting_and_whether_claude_code_is_there(web, claude, monkeypatch):
    ai = web.app.ai
    assert Chat(web.ctx, web.app.lock, exe=str(claude[0]), ai=ai).default_engine() == "claude_code"      # auto: Claude Code when found
    monkeypatch.setattr("moodle_app.services.chat.find_claude_cli", lambda: "")
    assert Chat(web.ctx, web.app.lock, ai=ai).default_engine() == "model"                              # ... else Model chat
    web.ctx.settings.chat = {"engine": "claude_code"}
    assert Chat(web.ctx, web.app.lock, ai=ai).default_engine() == "claude_code"                        # an explicit choice wins
    web.ctx.settings.chat = {"engine": "nonsense"}
    assert Chat(web.ctx, web.app.lock, ai=ai).default_engine() == "model"
    with pytest.raises(ChatError, match="engine is one of"):
        Chat(web.ctx, web.app.lock, ai=ai).create(Chat(web.ctx, web.app.lock, ai=ai).projects()[0]["id"], engine="x")


def test_model_chat_answers_from_the_attached_files_and_keeps_the_conversation(model):
    chat, mod, rel, log = model
    c = chat.create(chat.projects()[0]["id"], engine="model", rels=[rel])
    assert c["engine"] == "model" and c["rels"] == [rel]
    chat.send(c["id"], "What is the answer?")
    done = wait(chat, c["id"])
    reply = done["messages"][-1]
    assert reply["parts"] == [{"type": "text", "text": "It says 42."}] and reply["model"] == "qwen3" and reply["context"] == ["FILE: week1.md"]
    first = json.loads(log.read_text().splitlines()[0])["stdin"]
    assert "The answer is 42." in first and first.endswith("Student: What is the answer?")
    chat.send(c["id"], "And twice that?")
    wait(chat, c["id"])
    second = json.loads(log.read_text().splitlines()[1])["stdin"]
    assert "Student: What is the answer?" in second and "Assistant: It says 42." in second and second.endswith("Student: And twice that?")
    assert chat.list()[0]["title"] == "What is the answer?"


def test_model_chat_refuses_what_it_cannot_do_and_reports_errors_in_the_conversation(model, tmp_path):
    chat, mod, rel, log = model
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    chat.add_folder(str(outside))
    c = chat.create(str(outside), engine="model")
    with pytest.raises(ChatError, match="Use Claude Code"):
        chat.send(c["id"], "hi")                                              # a folder you added is Claude Code's, not the model's
    with pytest.raises(ChatError, match="at most 20"):
        chat.create(chat.projects()[0]["id"], engine="model", rels=[f"f{i}" for i in range(21)])
    c = chat.create(chat.projects()[0]["id"], engine="model", rels=["../secret.txt"])
    chat.send(c["id"], "hi")
    err = wait(chat, c["id"])["messages"][-1]
    assert err["error"] and not err["parts"] and not log.exists()             # refused before the model: nothing was sent
    chat.update(c["id"], rels=[rel])
    chat.send(c["id"], "hi again")
    assert wait(chat, c["id"])["messages"][-1]["parts"][0]["text"] == "It says 42."


def test_model_chat_stop_drops_the_answer_and_a_claude_code_chat_is_untouched(model, claude):
    chat, mod, rel, log = model
    web_exe = Chat(chat.x, chat.lock, exe=str(claude[0]), ai=chat.ai)
    web_exe.dir = chat.dir
    c = chat.create(chat.projects()[0]["id"], engine="model", rels=[rel])
    chat.x.settings.llm["env"]["FAKE_CLI_MODE"] = "ok"
    chat.send(c["id"], "stop me")
    chat.stop(c["id"])
    last = wait(chat, c["id"])["messages"][-1]
    assert last.get("stopped") or last["parts"]                                # (a very fast model may already have answered)
    k = web_exe.create(web_exe.projects()[0]["id"], engine="claude_code")
    web_exe.send(k["id"], "look")
    assert wait(web_exe, k["id"])["messages"][-1]["parts"] and len(runs(claude[1])) == 1


def test_state_names_the_model_and_suggests_claude_code_for_a_claude_chat_model(web, claude):
    chat = Chat(web.ctx, web.app.lock, exe=str(claude[0]), ai=web.app.ai)
    web.ctx.settings.llm = {"provider": "claude_cli", "model": "haiku", "executable": str(claude[0])}
    st = chat.state()
    assert st["engine"] == "claude_code" and [e["id"] for e in st["engines"]] == ["claude_code", "model"]
    assert st["target"]["where"] == "sent to Anthropic" and st["suggest_claude"] is True
    web.ctx.settings.llm = {"provider": "cli", "command": FAKE_CLI, "model": "qwen3", "local": True}
    st = chat.state()
    assert st["target"] == {**st["target"], "model": "qwen3", "where": "stays on this computer"} and st["suggest_claude"] is False


def test_chat_engine_is_an_editable_setting(web):
    s, r = req(web, "/api/settings", {"changes": {"chat.engine": "model"}})
    assert s == 200 and web.ctx.settings.chat == {"engine": "model"}
    assert req(web, "/api/settings", {"changes": {"chat.engine": "bogus"}})[0] == 400
    field = next(f for f in req(web, "/api/settings")[1]["fields"] if f["key"] == "chat.engine")
    assert field["value"] == "model" and [o[0] for o in field["options"]] == ["auto", "claude_code", "model"]


def test_claude_token_is_stored_private_reaches_claude_and_is_never_returned(web, claude, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    web.app.setup._env_token = False
    token = "sk-ant-oat01-" + "x" * 40
    assert req(web, "/api/setup/claude-token", {"token": token}, token=False)[0] == 403
    assert req(web, "/api/setup/claude-token", {"token": "short"})[0] == 400
    s, r = req(web, "/api/setup/claude-token", {"token": token})
    f = web.ctx.settings.home / ".claude_token"
    assert s == 200 and r["claude_token"] is True and token not in json.dumps(r)
    assert f.read_text().strip() == token and stat.S_IMODE(f.stat().st_mode) == 0o600
    assert token not in web.ctx.settings.config_path.read_text()
    chat = Chat(web.ctx, web.app.lock, exe=str(claude[0]), ai=web.app.ai)
    c = chat.create(chat.projects()[0]["id"], engine="claude_code")
    chat.send(c["id"], "hi")
    done = wait(chat, c["id"])
    assert runs(claude[1])[-1]["token_set"] is True
    assert token not in json.dumps(done) and token not in " ".join(runs(claude[1])[-1]["args"])          # not in the saved chat, not on the command line
    assert req(web, "/api/connections")[1]["items"][2]["claude_oauth"] is True
    s, r = req(web, "/api/setup/claude-token", {"token": ""})                                           # empty = remove
    assert s == 200 and r["claude_token"] is False and not f.exists() and "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ


def test_a_token_from_the_environment_is_not_overwritten_or_removed(web, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "from-env-" + "y" * 30)
    web.app.setup._env_token = True
    assert req(web, "/api/setup/claude-token", {"token": "sk-ant-oat01-" + "z" * 40})[0] == 400
    req(web, "/api/setup/claude-token", {"token": ""})
    assert os.environ["CLAUDE_CODE_OAUTH_TOKEN"].startswith("from-env-")


def test_test_claude_runs_one_tiny_call_and_shows_the_real_error(web, claude, monkeypatch):
    web.app._chat = Chat(web.ctx, web.app.lock, exe=str(claude[0]), ai=web.app.ai)
    assert req(web, "/api/setup/claude-test", {}, page="settings")[1]["ok"] is True
    (run,) = runs(claude[1])
    assert run["prompt"] == "Reply with the single word OK." and "--no-session-persistence" in run["args"] and run["args"][run["args"].index("--tools") + 1] == ""
    assert not Path(run["cwd"]).exists() or run["cwd"] != str(web.ctx.root)                              # an empty scratch folder, not your files
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "fail")
    s, r = req(web, "/api/setup/claude-test", {}, page="settings")
    assert s == 400 and "Invalid API key" in r["error"] and "claude setup-token" in r["error"]
    assert req(web, "/api/setup/claude-test", {}, page="chat")[0] == 403 and req(web, "/api/setup/claude-test", {})[0] == 403
