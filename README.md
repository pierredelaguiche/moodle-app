# Studyhall

Your Moodle courses, organized on your own computer. Formerly `moodle-app`.

A local companion for Moodle. It pulls your course files, deadlines and announcements into your own folder tree, records everything in a
SQLite database, and, only when you ask, writes study notes, study guides and audio guides with a model you choose. It runs on your
computer: the Python standard library, plus `pymupdf` for PDFs. It only ever **reads** from Moodle (4.x; the web service functions it uses are
in [docs/CAPABILITIES.md](docs/CAPABILITIES.md)). Your token and course files go nowhere except the model and voice engine you pick.

**Status: 2.0.0 beta 2**, the first versions meant for sharing: it works end to end, with rough edges. Please report problems. Tour: [pierredelaguiche.github.io/studyhall](https://pierredelaguiche.github.io/studyhall/).

**Renamed from moodle-app.** The command is now `studyhall` (`moodle-app` still works), and `STUDYHALL_*` replaces `MOODLE_APP_*` (the old names
still work). An existing `moodle-app` data folder and `moodle_app.db` keep being used, so nothing moves and native and Docker stay in step.

## Install and start
**Mac (Apple silicon):** download `studyhall-desktop-macos-arm64.dmg` from the [latest release](https://github.com/pierredelaguiche/studyhall/releases/latest),
drag Studyhall to Applications and open it (it is not signed yet: right-click › *Open* the first time). Pick your university, sign in to Moodle in
the window that opens and choose your study folder; Claude Code and the Kokoro voice install from *Settings › Add-ons*. No Python needed.

**From source (any system).** Needs Python 3.9 or newer ([python.org](https://www.python.org/downloads/); on Windows tick *Add python.exe to PATH*).

1. Get the code: `git clone <this repository>`, or *Code > Download ZIP* and unzip.
2. Start it: double-click `start.command` (macOS, Linux) or `start.bat` (Windows), or run `python3 start.py` (`py start.py` on Windows).

The first run creates a private `.venv` in the folder and installs the app; later runs start at once and reinstall when `pyproject.toml` changes.
Extra arguments go to `serve`, e.g. `python3 start.py --port 9000 --open none`. On macOS, if double-clicking is blocked, right-click › *Open* once.
To install it yourself: `python3 -m pip install -e ".[pdf]"`, then `studyhall serve`. Releases also ship a ready-to-run folder per system (no Python
needed; see its `README.txt`) and, once published to PyPI, `pipx install "studyhall[pdf]"`.

### Optional parts
Everything below is optional; the app says what is missing when you use a feature that needs it. `start.py` installs into `.venv`, so add extras with
that Python: `.venv/bin/python -m pip install -e ".[audio]"` (Windows: `.venv\Scripts\python -m pip install -e ".[audio]"`).

| Part | For | Install | Notes |
|---|---|---|---|
| `[pdf]` (pymupdf) | reading PDFs for notes, slide images | installed by `start.py` | without it, notes use text files only |
| Claude Code | Chat with Claude Code; notes on your Claude plan | *Settings › Add-ons* or [Anthropic's installer](https://docs.anthropic.com/en/docs/claude-code), then run `claude` once to sign in | or use an API key / another model instead |
| Kokoro add-on | audio guides, no Docker | *Settings › Add-ons › Kokoro voice* | about 1.2 GB in the data folder; the app runs it when needed; MP3 without ffmpeg |
| Model server | notes, chat, assistant on this computer | [Ollama](https://ollama.com), [LM Studio](https://lmstudio.ai) or llama.cpp | address `http://localhost:<port>/v1` |
| Voice server (Kokoro) | audio guides | `docker run -d -p 127.0.0.1:8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu` | set *Settings › Voice › Voice server address* to `http://localhost:8880/v1`; about 1.5 GB of memory |
| `[audio]` (Kokoro in the app) | audio guides, no server | the pip command above | Python **3.10 to 3.12** only; installs PyTorch (large; on Linux install the CPU build first: `pip install torch --index-url https://download.pytorch.org/whl/cpu`); downloads the voice model (about 330 MB, Hugging Face) on first use; Japanese and Chinese also need `pip install "misaki[ja]"` or `"misaki[zh]"` |
| `ffmpeg` | MP3 audio from `[audio]` | `brew install ffmpeg`, `apt install ffmpeg`, `winget install ffmpeg` | without it, audio is saved as WAV |

### Desktop app (macOS)
`desktop/` is a Tauri window around the same app: it starts the bundled server, shows the pages in its own window, and signs in to Moodle in a
second window that catches the token itself (no pasting). Releases ship it as a `.dmg`. To build it yourself: `desktop/build.sh` (needs Python 3.9+, Node, and Rust from
[rustup](https://rustup.rs)); the result is `desktop/src-tauri/target/release/bundle/macos/Studyhall.app`. It is unsigned, so macOS asks once
(right-click › *Open*). It uses the same data folder as `serve` and Docker.

### Docker
Needs Docker Compose 2.24 or newer.

    cp .env.example .env              # set STUDY_DIR and APP_DATA_DIR
    docker compose up -d --build
    docker compose logs app | grep '?t='     # the page's address with its token; it stays the same

- Only this computer can open it: the port is published on `127.0.0.1`; the token and Host checks are unchanged.
- State lives in the exact host directory set by `APP_DATA_DIR`, mounted at `/data`. Set it to the native canonical app home
  (`~/Library/Application Support/studyhall` on macOS) to share the database, settings and Moodle token with native/serve mode.
  Docker refuses to start if `APP_DATA_DIR` is missing. This is deliberately not `./data`.
- The study folder stays a Mac/host path in settings. Inside Docker it is found under the `STUDY_DIR` mount, so native and Docker share it.
  If it is outside `STUDY_DIR`, *Settings › Connections* offers *Let Docker see your home folder*: a command that writes `compose.override.yaml`
  (mounts `$HOME` at `/host`, git-ignored). Opt-in: the container can then reach your whole home folder.
- **Claude Code is not in the image** (it adds about 380 MB). If you use Claude Code, the native install is the better fit: it uses the `claude`
  you already have, signed in. Without it, Docker works with an API key (`ANTHROPIC_API_KEY` in `.env`), a model server, and *Model chat*.
  To add it anyway: `INSTALL_CLAUDE=1` in `.env`, then `docker compose up -d --build` (a rebuild; the app restarts). It has no browser to sign in:
  run `claude setup-token` on your computer and put the token in `.env` (`CLAUDE_CODE_OAUTH_TOKEN`) or paste it in *Settings › Connections ›
  AI model › Claude token…*; *Test Claude Code* shows the real error if it fails.
- A model server on your computer (Ollama, LM Studio, llama.cpp) is `http://host.docker.internal:<port>/v1`; tick *On this computer* for it.
- **Voice** for audio guides: `docker compose --profile voice up -d` starts Kokoro, which only the app can reach (`COMPOSE_PROFILES=voice` in `.env` keeps it on).
  It can be started while the app runs, with no rebuild or restart: the app looks for it each time (*Test voice*), once it has loaded (under a minute;
  the first start also downloads the image). `docker compose stop kokoro` stops it. Kokoro needs about 1.5 GB of memory: on Colima, start the VM
  with `--memory 4`.
- Run either Docker or the native app on one data folder, not both: the second one refuses to start and says where the other runs.
- Not available in the container: *Open in Finder/Explorer* and the system Trash (deleted files go to `data/trash`).

### First run
`serve` (or the Mac app) opens the app; the first time it opens **Help**, whose quick start has three steps: (1) your university (from the list, any Moodle
page, or even the student portal: the app finds the real address) and study folder (one folder per module), (2) *Sign in to Moodle*: the Mac app
catches the token itself; in a browser, paste the `moodlemobile://token=…` address Moodle redirects to (stored with mode 0600), (3) press
*Check Moodle* and tick files to fetch. Connecting a model is optional. The terminal equivalents are `studyhall init`, `token` and `courses`.
Data lives in `~/Library/Application Support/studyhall` (macOS), `~/.local/share/studyhall` (Linux) or `%APPDATA%\studyhall` (Windows);
override with `STUDYHALL_HOME` or `--home`. Keep it out of git and treat it like a password store.

## What it does
| Page | |
|---|---|
| Dashboard | counts, the next 7 days, deadlines, term progress, announcements |
| Files | Moodle beside your folders (grouped by Moodle section, or by week), an arrow from each new file to the folder it will go to; only files you tick are downloaded. *Organize* plans a tidy-up of the folders you select or of every module, with one Undo |
| AI | make notes (per week or whole term; slides without text can be read from a page image by a vision model), study guides and audio guides; chat with the course; library; prompts |
| Study | notes, PDFs and text in up to four tiles; Markdown with maths; an assistant that reads only what its context list shows |
| Chat | Claude Code in a folder you pick, or a plain model chat over files you add |
| Tracker, Calendar, Deadlines, Announcements | progress per week, month/week/agenda views, submission status, read/unread |
| Settings | connections (Moodle, study folder, models, voice, calendar feed), courses, options; accent colour, tint and gradient |

The full guide, including the models table, is in [docs/GUIDE.md](docs/GUIDE.md). In short:
- **AI is optional and explicit.** Nothing is sent to a model or voice engine without a confirm naming it and saying whether the text stays on
  this computer. Any provider works, one per task: Claude (API key or the signed-in `claude` command), OpenAI-compatible servers (Ollama, LM Studio…),
  or any command (`opencode run`, `ollama run`).
- **Your edits are safe.** Generated files you changed are never overwritten; saves are conflict-checked and backed up.
- **Check your institution's rules** on third-party AI before sending course material to a remote model.

## Commands
`serve`, `init`, `token`, `courses`, `status`, `sync`, `pending`, `download --all`, `deadlines`, `announcements`, `history`, `digest`, `ics`, `audit`,
`llm-check`, `notes MODULE`, `probe`. Run `studyhall <command> --help`; the guide lists what each does.

## Security
Binds to 127.0.0.1 (Docker: published on 127.0.0.1 only); needs a random access token and a local Host header; every path is resolved and confined to the
study folder; delete moves exactly one regular file to the trash and never follows symlinks; announcement HTML is reduced to text; the CSP is strict.
The Moodle token and any API or Claude token are stored with mode 0600 (or taken from the environment), used only for what they are for, and never returned
by the API or written to `config.json`. What leaves your computer and when: [docs/DATA-FLOW.md](docs/DATA-FLOW.md). Report security problems privately
([SECURITY.md](SECURITY.md)).

## Development
    python3 -m pip install -e ".[test]" && python3 -m pytest tests/unit      # mock Moodle and mock model/voice servers, no network
Browser tests (`tests/e2e`) need Playwright (`pip install playwright && playwright install chromium`) and are skipped without it. CI runs unit tests on
Linux, macOS and Windows, the browser tests on Linux, and builds the Docker image. See [CONTRIBUTING.md](CONTRIBUTING.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md),
[docs/ROADMAP.md](docs/ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md). Maths uses [KaTeX](https://katex.org) (MIT), bundled in `web/static/katex`.
The front end is plain JS with [Preact](https://preactjs.com) (MIT) and [htm](https://github.com/developit/htm) (Apache-2.0) for some pages, vendored in
`web/static/vendor`; there is still no build step.

## Licence
MIT, see [LICENSE](LICENSE).
