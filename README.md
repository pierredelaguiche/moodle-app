# Studyhall

Your Moodle courses, organized on your own computer. Formerly `moodle-app`.

A local companion for Moodle. It pulls your course files, deadlines and announcements into your own folder tree, records everything in a
SQLite database, and, only when you ask, writes study notes, study guides and audio guides with a model you choose. It runs on your
computer: the Python standard library, plus `pypdfium2` for PDFs. It only ever **reads** from Moodle (4.x; the web service functions it uses are
in [docs/CAPABILITIES.md](docs/CAPABILITIES.md)). Your token and course files go nowhere except the model and voice engine you pick.

**Status: 2.0.0 beta 3**, the first versions meant for sharing: it works end to end, with rough edges. Please report problems. Tour: [pierredelaguiche.github.io/studyhall](https://pierredelaguiche.github.io/studyhall/).

**Renamed from moodle-app.** The command is now `studyhall` (`moodle-app` still works), and `STUDYHALL_*` replaces `MOODLE_APP_*` (the old names
still work). An existing `moodle-app` data folder and `moodle_app.db` keep being used, so nothing moves and native and Docker stay in step.

## Install and start
### Which one should I use?
| | For | What you get | What you need |
|---|---|---|---|
| **Mac app** (recommended) | Macs with Apple silicon (M1 or newer; Apple menu › *About This Mac* shows the chip), macOS 11+ | Its own window, one-click Moodle sign-in, *Settings › Add-ons* | Nothing else |
| **Ready-to-run folder** | Windows, Linux | The app in your browser; you sign in to Moodle by pasting an address | Nothing else |
| **From the code** | Any computer, including Intel Macs | The same as the folder, always the latest version | Python from python.org |
| **Docker** (advanced) | People who already use Docker | The browser version in a container; no *Show in Finder*, no system Trash | Docker and a settings file |

Only the Mac app signs in to Moodle by itself. In the browser versions, *Help › Quick start* walks you through copying one address from Moodle.
Step-by-step pictures: [Getting started](docs/GUIDE.md#getting-started).

### Mac app
1. Download `studyhall-desktop-macos-arm64.dmg` from the [latest release](https://github.com/pierredelaguiche/studyhall/releases/latest).
2. Open it and drag **Studyhall** to **Applications**. Keep the `.dmg` in Downloads or delete it; it is not needed any more.
3. The app is not signed yet, so macOS refuses it the first time. Clear the download mark once in Terminal:
   ```bash
   xattr -d com.apple.quarantine /Applications/Studyhall.app
   ```
   Or open it once, then *System Settings › Privacy & Security* › **Open Anyway** (macOS 14 or earlier: right-click it › **Open** › **Open**).
4. Open Studyhall. Pick your university, press **Sign in to Moodle** and log in as usual, then choose your study folder.

Claude Code (for AI notes) and the Kokoro voice (for audio guides) install from *Settings › Add-ons*.

### Windows and Linux
1. Download `studyhall-windows-x86_64.zip` or `studyhall-linux-x86_64.zip` from the [latest release](https://github.com/pierredelaguiche/studyhall/releases/latest) and unzip it.
2. Windows: double-click `studyhall.exe` (if SmartScreen warns: *More info › Run anyway*). Linux: run `./studyhall`.
3. The app opens in your browser at the quick start.

### From the code
1. Install Python from [python.org](https://www.python.org/downloads/). On a Mac use that installer, not the Python that comes with macOS. On
   Windows tick *Add python.exe to PATH*.
2. [Download the code as a ZIP](https://github.com/pierredelaguiche/studyhall/archive/refs/heads/main.zip) and unzip it.
3. Double-click `start.command` (Mac, Linux) or `start.bat` (Windows). The first start takes a few minutes; later ones are quick. If a Mac blocks
   it, allow it once as for the Mac app (step 3 above).

### For developers
- `git clone https://github.com/pierredelaguiche/studyhall`, then `python3 start.py` (`py start.py` on Windows). The first run creates `.venv` and
  installs the app; it reinstalls when `pyproject.toml` changes. Extra arguments go to `serve`: `python3 start.py --port 9000 --open none`.
- Or install it yourself: `python3 -m pip install -e ".[pdf]"`, then `studyhall serve`. Once on PyPI: `pipx install "studyhall[pdf]"`.
- Optional parts for source installs (`[audio]`, a voice server, a model server, ffmpeg): [GUIDE › Optional parts](docs/GUIDE.md#optional-parts-code-version).
- The Mac app is `desktop/`, a Tauri window around the same server: `desktop/build.sh` builds it (needs Python 3.9+, Node, and Rust from
  [rustup](https://rustup.rs)) into `desktop/src-tauri/target/release/bundle/macos/Studyhall.app`; `--bundles app,dmg` also makes the `.dmg` in `bundle/dmg/`. All versions use the same data folder.

### Docker (advanced)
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
`serve` (or the Mac app) opens the setup wizard until setup is complete: (1) your university (from the list, any Moodle page, or even the
student portal: the app finds the real address), (2) *Sign in to Moodle*: the Mac app catches the token itself; in a browser, or with *Use my
browser instead* for a password manager, paste the `moodlemobile://token=…` address Moodle redirects to (stored with mode 0600), (3) your study
folder (one folder per module), (4) done: press *Check Moodle* and tick files to fetch. Connecting a model is optional. The terminal equivalents are `studyhall init`, `token` and `courses`.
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
