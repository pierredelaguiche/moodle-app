# Contributing

Bug reports, fixes and ideas are welcome. For a larger change, open an issue first so the design can be agreed.

## Set up
    python3 -m venv .venv && .venv/bin/pip install -e ".[test]" playwright && .venv/bin/playwright install chromium
    .venv/bin/python -m pytest tests/unit      # no network: mock Moodle, model and voice servers
    .venv/bin/python -m pytest tests/e2e       # browser tests

## Rules the code keeps
- Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) first. Each layer imports only from the layers below it.
- The core uses the Python standard library only; heavy dependencies go in optional extras or containers.
- Only `llm/providers.py` talks to models, `tts/providers.py` to voice engines, `moodle/` to Moodle, `db/` writes SQL.
- Long work runs as a job: queued, cancellable, with progress.
- New behaviour gets a setting with a sensible default.
- No explanatory comments or docstrings in source code; design notes go in `docs/ARCHITECTURE.md`.
- UI text is short: one fact in one place. `tests/unit/test_ui_text.py` checks the limits.
- The page DOM is built with `textContent` only, never `innerHTML`; the CSP stays strict.
- Secrets never go in `config.json`, the image or the repository.

## A change is ready when
- unit and browser tests pass, with new tests for new behaviour;
- UI changes were checked in screenshots, in light and dark mode;
- README, `docs/GUIDE.md`, `docs/ARCHITECTURE.md` and `CHANGELOG.md` describe the change.
