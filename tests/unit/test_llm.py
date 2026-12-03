import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from helpers import fake_command
from moodle_app.llm import providers as llm


class Srv:
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                code, obj = outer.replies.pop(0)
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        self.s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.s.server_address[1]}"
        threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def close(self):
        self.s.shutdown()
        self.s.server_close()


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(llm, "_sleep", lambda s: None)


def test_claude_request_shape_and_usage():
    s = Srv([(200, {"content": [{"type": "text", "text": "hi"}], "usage": {"input_tokens": 12, "output_tokens": 3}, "stop_reason": "end_turn"})])
    try:
        r = llm.ClaudeProvider("m1", "KEY", s.url).complete("SYS", "PROMPT", 99)
    finally:
        s.close()
    path, headers, body = s.seen[0]
    assert path == "/v1/messages" and headers["x-api-key"] == "KEY" and headers["anthropic-version"] == "2023-06-01"
    assert body == {"model": "m1", "max_tokens": 99, "system": "SYS", "messages": [{"role": "user", "content": "PROMPT"}]}
    assert (r.text, r.input_tokens, r.output_tokens, r.truncated) == ("hi", 12, 3, False)


def test_claude_truncation_flag():
    s = Srv([(200, {"content": [{"type": "text", "text": "cut"}], "stop_reason": "max_tokens"})])
    try:
        assert llm.ClaudeProvider("m", "k", s.url).complete("s", "p", 5).truncated
    finally:
        s.close()


def test_openai_compat_shape_and_local_detection():
    s = Srv([(200, {"choices": [{"message": {"content": "yo"}, "finish_reason": "length"}], "usage": {"prompt_tokens": 4, "completion_tokens": 2}})])
    try:
        p = llm.OpenAICompatProvider("qwen", s.url + "/v1")
        r = p.complete("S", "P", 10)
    finally:
        s.close()
    path, headers, body = s.seen[0]
    assert path == "/v1/chat/completions" and "authorization" not in {k.lower() for k in headers}
    assert body["messages"] == [{"role": "system", "content": "S"}, {"role": "user", "content": "P"}]
    assert r.truncated and r.input_tokens == 4 and not p.remote
    assert llm.OpenAICompatProvider("m", "https://api.example.com/v1", "k").remote


def _reply(text="yo", **msg):
    return (200, {"choices": [{"message": {"content": text, **msg}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}})


def test_openai_compat_local_has_no_token_limit_and_asks_for_no_thinking():
    s = Srv([_reply(), _reply(), _reply(), _reply()])
    try:
        llm.OpenAICompatProvider("m", s.url + "/v1").complete("S", "P", 3000)
        llm.OpenAICompatProvider("m", s.url + "/v1", local=False).complete("S", "P", 3000)
        llm.OpenAICompatProvider("m", s.url + "/v1", local=False, thinking=False).complete("S", "P", 5)
        llm.OpenAICompatProvider("m", s.url + "/v1", cap_output=True, thinking=True).complete("S", "P", 7)
    finally:
        s.close()
    local, hosted, hosted_off, capped = (b for _, _, b in s.seen)
    assert "max_tokens" not in local and local["chat_template_kwargs"] == {"enable_thinking": False}
    assert not {"reasoning_effort", "enable_thinking"} & set(local)
    assert hosted["max_tokens"] == 3000 and "chat_template_kwargs" not in hosted
    assert hosted_off["max_tokens"] == 5 and hosted_off["chat_template_kwargs"] == {"enable_thinking": False}
    assert capped["max_tokens"] == 7 and "chat_template_kwargs" not in capped


def test_openai_compat_retries_without_the_no_thinking_fields_on_http_400():
    s = Srv([(400, {"error": "unknown field enable_thinking"}), _reply("ok"), _reply("again")])
    try:
        p = llm.OpenAICompatProvider("m", s.url + "/v1")
        assert p.complete("S", "P", 10).text == "ok"
        assert p.complete("S", "P", 10).text == "again"
    finally:
        s.close()
    first, second, third = (b for _, _, b in s.seen)
    assert "chat_template_kwargs" in first and "chat_template_kwargs" not in second and "chat_template_kwargs" not in third


def test_openai_compat_says_when_the_model_only_thought():
    s = Srv([_reply("", reasoning_content="Thinking Process: 1. Analyze..."), _reply("")])
    try:
        p = llm.OpenAICompatProvider("m", s.url + "/v1")
        with pytest.raises(llm.LLMError, match="only its reasoning and no answer.*Turn thinking off"):
            p.complete("S", "P", 10)
        with pytest.raises(llm.LLMError, match="^empty answer$"):
            p.complete("S", "P", 10)
    finally:
        s.close()


def test_openai_compat_waits_longer_for_a_local_server(monkeypatch):
    seen = []
    monkeypatch.setattr(llm, "_post_json", lambda url, headers, body, **kw: seen.append(kw) or _reply("ok")[1])
    llm.OpenAICompatProvider("m", "http://localhost:1234/v1").complete("S", "P", 5)
    llm.OpenAICompatProvider("m", "https://api.example.com/v1", "k").complete("S", "P", 5)
    llm.OpenAICompatProvider("m", "http://localhost:1234/v1", timeout=90).complete("S", "P", 5)
    assert [k["timeout"] for k in seen] == [3600.0, 300.0, 90.0]


def test_make_provider_passes_thinking_and_cap_output(tmp_path):
    p = llm.make_provider({"provider": "openai_compat", "model": "m", "base_url": "http://localhost:1234/v1", "thinking": True, "cap_output": True}, tmp_path)
    assert p.thinking is True and p.cap_output is True and not p._no_think()
    p = llm.make_provider({"provider": "openai_compat", "model": "m", "base_url": "http://localhost:1234/v1"}, tmp_path)
    assert p.thinking is None and p.cap_output is False and p._no_think()


def test_retry_on_429_then_success_and_hard_failure():
    s = Srv([(429, {"error": "slow"}), (200, {"content": [{"type": "text", "text": "ok"}]})])
    try:
        assert llm.ClaudeProvider("m", "k", s.url).complete("s", "p", 5).text == "ok"
    finally:
        s.close()
    s = Srv([(401, {"error": "bad key"})])
    try:
        with pytest.raises(llm.LLMError, match="HTTP 401"):
            llm.ClaudeProvider("m", "k", s.url).complete("s", "p", 5)
    finally:
        s.close()


def test_cache_hits_skip_the_network_and_truncated_is_not_cached(tmp_path):
    s = Srv([(200, {"content": [{"type": "text", "text": "one"}], "usage": {"input_tokens": 1, "output_tokens": 1}}),
             (200, {"content": [{"type": "text", "text": "cut"}], "stop_reason": "max_tokens"}),
             (200, {"content": [{"type": "text", "text": "full"}]})])
    try:
        c = llm.CachedProvider(llm.ClaudeProvider("m", "k", s.url), tmp_path / "c")
        assert c.complete("s", "p", 5).text == "one"
        again = c.complete("s", "p", 5)
        assert again.text == "one" and again.cached and len(s.seen) == 1
        assert c.complete("s", "other", 5).truncated
        assert c.complete("s", "other", 5).text == "full"
    finally:
        s.close()


def test_make_provider_key_sources(tmp_path, monkeypatch):
    for n in ("ANTHROPIC_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(llm, "find_claude_cli", lambda: "")
    with pytest.raises(llm.LLMError, match="claude. command"):
        llm.make_provider({"provider": "claude"}, tmp_path)
    (tmp_path / ".llm_key").write_text("filekey\n")
    assert llm.make_provider({"provider": "claude", "key_file": ".llm_key"}, tmp_path).api_key == "filekey"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "envkey")
    assert llm.make_provider({"provider": "claude", "key_file": ".llm_key"}, tmp_path).api_key == "envkey"
    with pytest.raises(llm.LLMError, match="provider"):
        llm.make_provider({"provider": "nope"}, tmp_path)
    assert "local" in llm.make_provider({"provider": "openai_compat", "model": "m", "base_url": "http://localhost:11434/v1"}, tmp_path).destination


def _fake_claude(tmp_path, **kw):
    return fake_command(tmp_path / "claude", **kw)


def test_claude_cli_provider(tmp_path, monkeypatch):
    for n in ("ANTHROPIC_API_KEY", "LLM_API_KEY"):
        monkeypatch.delenv(n, raising=False)
    exe = _fake_claude(tmp_path, args_to=tmp_path / "args", out='{"result":"hi","is_error":false,"stop_reason":"end_turn",'
                                                              '"usage":{"input_tokens":3,"cache_read_input_tokens":10,"output_tokens":2}}\n')
    monkeypatch.setattr(llm, "find_claude_cli", lambda: exe)
    p = llm.make_provider({}, tmp_path)
    assert p.name == "claude_cli" and p.model == "haiku" and "claude command" in p.destination
    r = p.complete("sys", "prompt", 100)
    assert (r.text, r.input_tokens, r.output_tokens) == ("hi", 13, 2)
    args = (tmp_path / "args").read_text()
    assert "--model haiku" in args and "--tools" in args and "--setting-sources" in args


def test_claude_cli_errors_and_key_preferred(tmp_path, monkeypatch):
    exe = _fake_claude(tmp_path, out='{"is_error":true,"result":"Please login"}\n', code=1)
    with pytest.raises(llm.LLMError, match="log in"):
        llm.ClaudeCLIProvider("haiku", exe).complete("s", "p", 10)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    p = llm.make_provider({"provider": "auto", "model": "haiku"}, tmp_path)
    assert p.name == "claude" and p.model == "claude-haiku-5-5"


def test_pdf_text_is_extracted_once(tmp_path, monkeypatch):
    from moodle_app.notes import extract as ex
    calls = []
    monkeypatch.setattr(ex, "_extract_pdf", lambda p: calls.append(p) or "<!-- p.1 -->\nhello")
    ex.configure_cache(tmp_path / "cache")
    try:
        pdf = tmp_path / "a.pdf"
        pdf.write_bytes(b"%PDF-1")
        assert ex.extract_info(pdf) == ("<!-- p.1 -->\nhello", False)
        assert ex.extract_info(pdf) == ("<!-- p.1 -->\nhello", True)
        assert len(calls) == 1
        first = set((tmp_path / "cache").glob("*.txt"))
        pdf.write_bytes(b"%PDF-1 changed")
        assert ex.extract_info(pdf)[1] is False and len(calls) == 2
        files = set((tmp_path / "cache").glob("*.txt"))
        assert len(files) == 2 and len(first) == 1
        import os
        os.utime(next(iter(first)), (1, 1))
        assert ex.prune_cache() == 1 and ex.extract_info(pdf)[1] is True
    finally:
        ex.configure_cache(None)


def test_claude_cli_retries_without_token_overrides_and_diagnose(tmp_path, monkeypatch):
    ok = json.dumps({"result": "ready", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}})
    bad = json.dumps({"is_error": True, "result": "API Error: 400 thinking.enabled.budget_tokens: Input should be >= 1024"})
    (tmp_path / "ok.json").write_text(ok)
    (tmp_path / "bad.json").write_text(bad)
    exe = _fake_claude(tmp_path, out=tmp_path / "ok.json",
                       before=f"if os.environ.get('CLAUDE_CODE_MAX_OUTPUT_TOKENS'): sys.stdout.write(open({str(tmp_path / 'bad.json')!r}).read()); sys.exit(1)")
    assert llm.ClaudeCLIProvider("haiku", exe).complete("s", "p", 50).text == "ready"
    for n in ("ANTHROPIC_API_KEY", "LLM_API_KEY"):
        monkeypatch.delenv(n, raising=False)
    lines = llm.diagnose({"executable": exe, "key_file": ".llm_key"}, tmp_path)
    assert "API key: none" in lines[0] and exe in lines[1]
    (tmp_path / ".llm_key").write_text("k")
    assert "found in" in llm.diagnose({"executable": exe, "key_file": ".llm_key"}, tmp_path)[0]


def test_limits_parse_and_guard():
    now = 1_800_000_000
    info = {"status": "allowed", "overageStatus": "rejected", "isUsingOverage": False,
            "unifiedWindows": {"five_hour": {"utilization": 0.85, "resetsAt": now + 600, "status": "allowed"},
                               "seven_day": {"utilization": 0.1, "resetsAt": now + 9999, "status": "allowed"}}}
    lim = llm.parse_limits(info, now)
    assert "85%" in llm.limits_problem(lim, 0.8, now)
    assert llm.limits_problem(lim, 0.9, now) is None
    assert llm.limits_problem(lim, 0.8, now + 700) is None
    lim["using_overage"] = True
    assert "extra" in llm.limits_problem(lim, 0.9, now)
    lim["using_overage"] = False
    lim["windows"]["seven_day"]["status"] = "rejected"
    assert "7-day limit is reached" in llm.limits_problem(lim, 0.9, now)


def test_claude_cli_stream_learns_limits_and_refuses_when_high(tmp_path):
    ev = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.9, "resetsAt": 4_000_000_000, "status": "allowed"}}}}
    res = {"type": "result", "result": "hi", "is_error": False, "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}
    (tmp_path / "o.txt").write_text(json.dumps(ev) + "\n" + json.dumps(res) + "\n")
    exe = _fake_claude(tmp_path, out=tmp_path / "o.txt")
    p = llm.ClaudeCLIProvider("haiku", exe)
    assert p.complete("s", "p", 100).text == "hi" and p.limits["windows"]["five_hour"]["util"] == 0.9
    with pytest.raises(llm.LLMLimit, match="90%"):
        p.complete("s", "p", 100)
    assert p.complete("s", "p", 100, check=False).text == "hi"



FAKE_CLI = [__import__("sys").executable, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "fake_cli.py")]


def _runs(log):
    return [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()]


def test_task_config_falls_back_to_the_default_and_a_new_provider_starts_clean():
    cfg = {"provider": "claude", "model": "haiku", "key_file": ".llm_key", "stop_at": 0.7,
           "tasks": {"audio_script": {"provider": "openai_compat", "base_url": "http://localhost:11434/v1", "model": "qwen3:14b"},
                     "guide": {"model": "sonnet"}, "ask": {"provider": "", "model": ""}}}
    default = {"provider": "claude", "model": "haiku", "key_file": ".llm_key", "stop_at": 0.7}
    assert llm.task_config(cfg) == llm.task_config(cfg, "notes") == llm.task_config(cfg, "nope") == default
    assert llm.task_config(cfg, "ask") == default
    assert llm.task_config(cfg, "guide") == {**default, "model": "sonnet"}

    assert llm.task_config(cfg, "audio_script") == {"provider": "openai_compat", "base_url": "http://localhost:11434/v1", "model": "qwen3:14b", "stop_at": 0.7}
    assert llm.task_config(None, "notes") == {} and set(llm.TASKS) == {"notes", "guide", "audio_script", "chat", "ask", "vision"}


def test_make_provider_per_task(tmp_path, monkeypatch):
    for n in ("ANTHROPIC_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "MY_KEY"):
        monkeypatch.delenv(n, raising=False)
    (tmp_path / ".llm_key").write_text("filekey\n")
    cfg = {"provider": "claude", "model": "haiku", "key_file": ".llm_key",
           "tasks": {"audio_script": {"provider": "openai_compat", "base_url": "http://localhost:11434/v1", "model": "qwen3:14b"},
                     "chat": {"provider": "cli", "command": FAKE_CLI, "model": "x/y"},
                     "ask": {"provider": "openai_compat", "base_url": "http://ollama:11434/v1", "model": "m", "local": True, "key_env": "MY_KEY"}}}
    notes, audio, chat, ask = (llm.make_provider(cfg, tmp_path, task=t) for t in ("notes", "audio_script", "chat", "ask"))
    assert (notes.name, notes.model, notes.where) == ("claude", llm.ALIASES["haiku"], "sent to Anthropic")
    assert (audio.name, audio.model, audio.where) == ("openai_compat", "qwen3:14b", "stays on this computer")
    assert audio.api_key == ""
    assert (chat.name, chat.model, chat.remote) == ("cli", "x/y", True) and chat.where.startswith("sent to the ")
    assert ask.where == "stays on this computer"
    monkeypatch.setenv("MY_KEY", "k2")
    assert llm.make_provider(cfg, tmp_path, task="ask").api_key == "k2"
    assert llm.OpenAICompatProvider("m", "https://api.example.com/v1").where == "sent to api.example.com"
    assert llm.CachedProvider(audio, tmp_path / "c").where == audio.where


def test_cli_provider_prompt_on_stdin(tmp_path):
    log = tmp_path / "log.jsonl"
    p = llm.CLIProvider(FAKE_CLI + ["run", "-m", "{model}"], model="qwen", env={"FAKE_CLI_LOG": str(log), "FAKE_CLI_ANSWER": "hello"})
    r = p.complete("SYS", "PROMPT", 50)
    (run,) = _runs(log)
    assert r.text == "hello"
    assert run["args"] == ["run", "-m", "qwen"] and run["stdin"] == "SYS\n\nPROMPT"
    assert run["cwd"] != str(tmp_path) and not __import__("os").path.exists(run["cwd"])
    assert (r.input_tokens, r.output_tokens) == (llm.estimate_tokens("SYS\n\nPROMPT"), llm.estimate_tokens("hello"))
    assert p.destination.endswith("command, model qwen") and p.remote


def test_cli_provider_prompt_and_system_as_arguments(tmp_path):
    log = tmp_path / "log.jsonl"
    nasty = 'a "quoted" $HOME; rm -rf / `x` {model}'
    p = llm.CLIProvider(FAKE_CLI + ["-s", "{system}", "--", "say: {prompt}"], local=True, env={"FAKE_CLI_LOG": str(log)})
    assert p.complete("SYS", nasty, 50).text == "ready"
    (run,) = _runs(log)
    assert run["args"] == ["-s", "SYS", "--", "say: " + nasty] and run["stdin"] == ""
    assert p.where == "stays on this computer" and "local" in p.destination
    with pytest.raises(llm.LLMError, match="too long"):
        p.complete("s", "x" * (llm.ARG_MAX + 1), 5)


def test_cli_provider_errors_and_command_forms(tmp_path):
    with pytest.raises(llm.LLMError, match="needs a command"):
        llm.CLIProvider([])
    with pytest.raises(llm.LLMError, match="was not found"):
        llm.CLIProvider(["no-such-program-xyz", "run"])
    with pytest.raises(llm.LLMError, match=r"failed \(exit 3\): fake-cli: not signed in"):
        llm.CLIProvider(FAKE_CLI, env={"FAKE_CLI_MODE": "fail"}).complete("s", "p", 5)
    with pytest.raises(llm.LLMError, match="printed no answer"):
        llm.CLIProvider(FAKE_CLI, env={"FAKE_CLI_MODE": "empty"}).complete("s", "p", 5)
    assert llm.split_command('opencode run -m "{model}" {prompt}') == ["opencode", "run", "-m", "{model}", "{prompt}"]
    with pytest.raises(llm.LLMError, match="cli command"):
        llm.split_command('unclosed "quote')
    p = llm.make_provider({"provider": "cli", "command": FAKE_CLI, "local": True}, tmp_path, cache_dir=tmp_path / "c")
    assert p.complete("s", "p", 5).text == "ready" and p.complete("s", "p", 5).cached


def test_a_command_line_is_split_the_same_way_it_is_shown_on_every_system():
    from moodle_app import config
    assert config.split_args('opencode run -m "{model}" {prompt}') == ["opencode", "run", "-m", "{model}", "{prompt}"]

    win = config.split_args('C:\\Tools\\llm.exe -m {model} "two words" \'x y\'', windows=True)
    assert win == ["C:\\Tools\\llm.exe", "-m", "{model}", "two words", "x y"]
    assert config.split_args('"C:\\Program Files\\o\\o.exe" run', windows=True) == ["C:\\Program Files\\o\\o.exe", "run"]
    for args, windows in ((["C:\\Program Files\\o\\o.exe", "run", "{prompt}", "a b"], True), (["/opt/my tools/llm", "-s", "{system}", "it's"], False)):
        assert config.split_args(config.join_args(args, windows), windows) == args
    assert config.join_args(["opencode", "run", "{prompt}"], False) == "opencode run {prompt}"
    with pytest.raises(ValueError):
        config.split_args('unclosed "quote', windows=False)


def test_describe_image_bodies_and_refusals(monkeypatch):
    import base64
    from moodle_app.llm import providers as P
    seen = []
    monkeypatch.setattr(P, "_post_json", lambda url, headers, body, **kw: seen.append((url, body)) or
                        ({"choices": [{"message": {"content": "a graph"}, "finish_reason": "stop"}], "usage": {}} if "chat/completions" in url
                         else {"content": [{"type": "text", "text": "a graph"}], "usage": {}}))
    png = b"\x89PNGdata"
    b64 = base64.b64encode(png).decode()
    assert P.OpenAICompatProvider("m", "http://localhost:1234/v1").describe_image("s", "p", png, 50).text == "a graph"
    part = seen[-1][1]["messages"][1]["content"][1]
    assert part == {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}
    assert P.ClaudeProvider("m", "k").describe_image("s", "p", png, 50).text == "a graph"
    assert seen[-1][1]["messages"][0]["content"][0]["source"]["data"] == b64
    with pytest.raises(P.LLMError, match="cannot read images"):
        P.CLIProvider(["echo"], "m").describe_image("s", "p", png, 50)
