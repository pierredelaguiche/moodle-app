# Working on moodle-app

Python, stdlib-only core + plain JS front end (no build step), SQLite. Read `docs/ARCHITECTURE.md` before changing a layer; user-facing behaviour is in
`docs/GUIDE.md`; ideas and open points are in `docs/ROADMAP.md`. If a design is wrong or impossible in the code, stop and say so; never diverge silently.

## Working
- Report: files changed (one line each), test results, anything deferred or doubtful. Concise; no recap, no flattery.
- Never commit, push or delete files unless asked. Ask before anything irreversible.

## Architecture (non-negotiable)
- Keep the layer rule in ARCHITECTURE.md: each layer imports only from those below it.
- `llm/providers.py` is the only code that talks to LLM APIs or model commands; `tts/providers.py` the only code that talks to TTS; `moodle/` the only
  code that talks to Moodle; `db/` the only code that writes SQL.
- The core stays stdlib-only. Heavy dependencies go in optional extras (`[pdf]`, `[audio]`) or containers.
- Long work runs as a `Job` (`web/jobs.py`): queued, cancellable at safe points (`ctx.check()`), progress reported.
- New behaviour gets a config key with a sensible default, not a hard-coded choice (the app is open source).

## Security (keep intact)
- Localhost only; per-run token; Host check; paths confined to the study folder; delete = one regular file to the trash.
- In Docker the app listens on the container network (`MOODLE_APP_BIND`); compose publishes on 127.0.0.1 only.
- CSP stays strict; the only additions so far are `media-src 'self' blob:` (audio) and `blob:` for previews.
- Model and voice endpoints are allowed per page (`Handler.LLM_ALLOW` + its unit test). Update both when a page needs a new path.
- Nothing is sent to a model without a confirm that names the model and says whether the text stays on this computer
  (`modelLine` / `confirmSend` in core.js; plan confirms on the AI page and the Study quick menu).
- Secrets never go in config.json, the image or the repo: key files (mode 0600), environment, or `.env` (git-ignored). Never read or print `.env`.

## Tests
- `python3 -m pytest tests/unit` and the Playwright tests in `tests/e2e` after every change. No network: use the mocks (`tests/mock_moodle.py`,
  `tests/fake_claude.py`, `tests/fake_cli.py`, `tests/mock_tts.py`).
- Known failures, do not fix unasked; report only if their failure changes:
  `test_ai_course.py::test_plan_covers_all_modules_and_select_limits_what_runs`, `test_web.py::test_badges_digest_tracker_overview`,
  `test_web.py::test_reviewed_flow_over_http_marks_only_downloaded_files`, `test_files_ui.py::test_expand_and_collapse_on_the_moodle_side`,
  `test_ui.py::test_markdown_preview_typesets_maths` (and `test_ui.py::test_overdue_deadline_ticked_done_leaves_the_list`, which looks date-dependent).
- For UI changes, take Playwright screenshots and check them before reporting.

## Code and text
- A docstring per module and public function (contract + why); JSDoc on shared JS helpers. Inline comments say why, not what.
- UI text: short, one fact in one place. Card intros at most one line; detail goes in a `title` tooltip or the Help page. `tests/unit/test_ui_text.py`
  enforces this (literals ≤140 chars, intros ≤110, outside `guide.js`).
- The DOM helper sets `textContent` only; never `innerHTML`.

## Docs
- Update README, docs/GUIDE.md, docs/ARCHITECTURE.md and CHANGELOG.md in the same change as the code. Concise, no padding.
- Say in the CHANGELOG when a change needs a Docker rebuild (`docker compose up -d --build`).
