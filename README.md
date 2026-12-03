# moodle-app

A local companion for Moodle. It pulls your course files, deadlines and announcements into your own folder tree, records everything in a
SQLite database, and, only when you ask, writes study notes, study guides and audio guides with a model you choose. It runs on your
computer: the Python standard library, plus `pymupdf` for PDFs. It only ever **reads** from Moodle (4.x; the web service functions it uses are
in [docs/CAPABILITIES.md](docs/CAPABILITIES.md)). Your token and course files go nowhere except the model and voice engine you pick.

**Status: 1.0.0 beta 1.** Feature complete; expect rough edges. Please report problems.

## Install and start
Needs Python 3.9 or newer ([python.org](https://www.python.org/downloads/); on Windows tick *Add python.exe to PATH*).

1. Get the code: `git clone <this repository>`, or *Code > Download ZIP* and unzip.
2. Start it: double-click `start.command` (macOS, Linux) or `start.bat` (Windows), or run `python3 start.py` (`py start.py` on Windows).

The first run creates a private `.venv` in the folder and installs the app; later runs start at once and reinstall when `pyproject.toml` changes.
Extra arguments go to `serve`, e.g. `python3 start.py --port 9000 --open none`. On macOS, if double-clicking is blocked, right-click › *Open* once.
To install it yourself: `python3 -m pip install -e ".[pdf]"`, then `moodle-app serve`. Releases also ship a ready-to-run folder per system (no Python
needed; see its `README.txt`) and, once published to PyPI, `pipx install "moodle-app[pdf]"`.

### Docker
Needs Docker Compose 2.24 or newer.

    cp .env.example .env              # set STUDY_DIR and APP_DATA_DIR
    docker compose up -d --build
    docker compose logs app | grep '?t='     # the page's address with its token; it stays the same

- Only this computer can open it: the port is published on `127.0.0.1`; the token and Host checks are unchanged.
- State lives in the exact host directory set by `APP_DATA_DIR`, mounted at `/data`. Set it to the native canonical app home
  (`~/Library/Application Support/moodle-app` on macOS) to share the database, settings and Moodle token with native/serve mode.
  Docker refuses to start if `APP_DATA_DIR` is missing. This is deliberately not `./data`.
- The study folder stays a Mac/host path in settings. Inside Docker it is found under the `STUDY_DIR` mount, so native and Docker share it.
  If it is outside `STUDY_DIR`, *Settings › Connections* offers *Let Docker see your home folder*: a command that writes `compose.override.yaml`
  (mounts `$HOME` at `/host`, git-ignored). Opt-in: the container can then reach your whole home folder.
- **Claude Code** has no browser to sign in inside the container: run `claude setup-token` on your computer and put the token in `.env`
  (`CLAUDE_CODE_OAUTH_TOKEN`) or paste it in *Settings › Connections › AI model › Claude token…*; *Test Claude Code* shows the real error if it fails.
  `ANTHROPIC_API_KEY` works too. `INSTALL_CLAUDE=0` builds without Claude Code.
- A model server on your computer (Ollama, LM Studio, llama.cpp) is `http://host.docker.internal:<port>/v1`; tick *On this computer* for it.
- **Voice** for audio guides: `docker compose --profile voice up -d` starts Kokoro, which only the app can reach (`COMPOSE_PROFILES=voice` in `.env` keeps it on).
  Without Docker: `pip install ".[audio]"` runs Kokoro inside the app. Kokoro needs about 1.5 GB: on Colima, start the VM with `--memory 4`.
- Run either Docker or the native app on one data folder, not both: the second one refuses to start and says where the other runs.
- Not available in the container: *Open in Finder/Explorer* and the system Trash (deleted files go to `data/trash`).

### First run
`serve` opens the app; the first time it opens **Help**, whose quick start has four steps: (1) your Moodle address and study folder (one folder per
module), (2) sign in on the page it opens and paste the `moodlemobile://token=…` address Moodle redirects to (stored with mode 0600), (3) press
*Check Moodle* and tick files to fetch, (4) optionally connect a model. The terminal equivalents are `moodle-app init`, `token` and `courses`.
Data lives in `~/Library/Application Support/moodle-app` (macOS), `~/.local/share/moodle-app` (Linux) or `%APPDATA%\moodle-app` (Windows);
override with `MOODLE_APP_HOME` or `--home`. Keep it out of git and treat it like a password store.

## What it does
| Page | |
|---|---|
| Dashboard | counts, the next 7 days, deadlines, term progress, announcements |
| Files | Moodle beside your folders (grouped by Moodle section, or by week), an arrow from each new file to the folder it will go to; only files you tick are downloaded |
| AI | make notes (per week or whole term; slides without text can be read from a page image by a vision model), study guides and audio guides; chat with the course; library; prompts |
| Study | notes, PDFs and text in up to four tiles; Markdown with maths; an assistant that reads only what its context list shows |
| Chat | Claude Code in a folder you pick, or a plain model chat over files you add |
| Tracker, Calendar, Deadlines, Announcements | progress per week, month/week/agenda views, submission status, read/unread |
| Settings | connections (Moodle, study folder, models, voice, calendar feed), courses, options |

The full guide, including the models table, is in [docs/GUIDE.md](docs/GUIDE.md). In short:
- **AI is optional and explicit.** Nothing is sent to a model or voice engine without a confirm naming it and saying whether the text stays on
  this computer. Any provider works, one per task: Claude (API key or the signed-in `claude` command), OpenAI-compatible servers (Ollama, LM Studio…),
  or any command (`opencode run`, `ollama run`).
- **Your edits are safe.** Generated files you changed are never overwritten; saves are conflict-checked and backed up.
- **Check your institution's rules** on third-party AI before sending course material to a remote model.

## Commands
`serve`, `init`, `token`, `courses`, `status`, `sync`, `pending`, `download --all`, `deadlines`, `announcements`, `history`, `digest`, `ics`, `audit`,
`llm-check`, `notes MODULE`, `probe`. Run `moodle-app <command> --help`; the guide lists what each does.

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

## Licence
MIT, see [LICENSE](LICENSE).
