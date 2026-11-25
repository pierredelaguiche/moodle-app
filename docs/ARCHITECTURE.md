# Architecture

Python standard library only in the core (heavy dependencies live in extras `[pdf]`, `[audio]` or containers), SQLite, and a plain JS front end with no
build step. Read this before changing a layer.

## Layers
Each layer imports only from the ones below it, so pieces are testable alone and replaceable.

```
cli.py            web/server.py (HTTP) -> web/app.py (backend)    entry points, no business logic
                  web/jobs.py (queue)   web/static/ (front end)
services/         sync, files, layout, notes, ai, audio, chat,    one use-case each, take a Ctx
                  setup, tracker, digest, calendar, editor, ics
notes/ llm/ tts/  planning + extraction + prompts; LLM providers; the ONLY code that talks to LLMs / TTS (llm/providers.py, tts/providers.py). `notes/pages.py` finds weak PDF pages and renders them; the picture goes out only through `Provider.describe_image`
moodle/           client, auth, fetch, probe                       the ONLY code that talks to Moodle
db/               connection, migrations, repos                    the ONLY code that writes SQL
domain/           classify, duplicates, weeks, years, util         pure rules (folder reads only)
config.py, host/  settings + data dir; OS actions (trash)          swappable per platform
```
`services/context.py` (`Ctx`) carries settings, the connection, the Moodle client, a logger, a clock, and the job hooks `check`, `progress`, `detail`, so tests
inject fakes. Conventions: a docstring per module and public function; new behaviour gets a config key with a default; secrets never go in `config.json`,
the image or the repo (key files mode 0600, the environment, or a git-ignored `.env`).

## Sync and data
`moodle.fetch` (network, defensive) → plain records → `services/sync.py` (a transaction per course) → `db/repos.py`. Fetchers return `None` when a function
fails, and sync only marks a deadline "gone" for sources that returned a list, so an API failure never wipes data. Every run is a row in `runs`; every
difference is a row in `changes` (History and "since last visit").

SQLite with `schema_version` and forward-only `db/migrations/NNNN_name.sql`, each in a transaction. Paths are relative to `dest_root` with `/`, so moving
the study folder or switching OS does not break records; foreign keys are on.

| Table | Holds |
|---|---|
| `settings` | JSON key/value (site release, ICS key, voice speed factors, …) |
| `courses`, `sections`, `activities` | what Moodle says exists; `courses.tracked` = matched to a local folder |
| `files` | every Moodle file and what happened to it (`pending/downloaded/ignored`, `adopted`, `rel_path`, version signature) |
| `deadlines` | stable id `course:cmid:kind`; your `hidden/done/note` survive syncs; `seq` bumps on a moved date |
| `announcements` | news-forum posts (HTML stored, shown as text), `read` flag |
| `runs`, `changes` | history |
| `notes_manifest` | generated files the tool owns, with hashes that protect your edits |
| `reviewed`, `events`, `file_targets`, `todos` | studied files; your calendar entries; where you want a pending file; (`todos`: schema only) |

**Behaviour that must not change** (tests in `tests/unit/test_files.py`): only ticked files download and ignored ones stay ignored; every file has a stable
key (`course:cmid:filepath+filename`); a copy anywhere in the module is matched before a file counts as new; a tracked file you moved is followed; layout
is `<Module>/<Category>/<file>` by first keyword hit; `Week NN/` folders form at the threshold and a category already divided by weeks takes every new file
into its week; updated files archive the old copy in `_old_versions/`; the web rules below.

## Web layer
| Part | Where | Knows about |
|---|---|---|
| Front end | `web/static/` (`core.js` helpers, router, selection, jobs; one file per page) | `/api/*` JSON only |
| HTTP | `web/server.py` (`Handler`, `make_server`, `run`) | requests, access rules, routing to `App` |
| Backend | `web/app.py` (`App`), `web/jobs.py`, the services | no HTTP |

Access rules: localhost only (in Docker `MOODLE_APP_BIND`, published on 127.0.0.1), a per-run token, a Host check, paths confined to the study folder, delete =
one regular file to the trash. The DOM helper sets `textContent` only, never `innerHTML`. The CSP is strict (own scripts and styles; `blob:` only for
previews; `media-src 'self' blob:` for audio). `/static/<name>.js|css` is whitelisted by pattern; every `/api/*` call needs the token.
Start-up: `run` refuses a port something answers on, listens, prints the address, then queues the first check as a normal job; `App.refresh` gives up the
lock while a Moodle request is in flight, so reads are answered during a check.

**Model endpoints** are allowed per page: `Handler.LLM_ALLOW` lists every path that can reach a model or voice engine and the pages (`X-Page`) that may call
it; the server refuses other pairs, and a unit test checks the table and that no script names a path its page may not call. `/api/chat/*` needs `X-Page: chat`.

## Jobs
Every long action is a `Job` (`web/jobs.py`) submitted through `App.start`; the request returns `{job: id}` at once.
- **Queue**: one at a time (one database connection); a new job waits. Downloads fetch in parallel inside their job (`sync.parallel_downloads`).
- **Order**: `USER` work before waiting `BACKGROUND` checks; a second check joins the waiting one (`coalesce`).
- **Cancel**: services call `ctx.check()` at safe points (between courses, files, notes, audio pieces), raising `Cancelled`, a `BaseException` that `except
  Exception` blocks do not swallow; transactions roll back and runs close as not ok. `ctx.progress` and `ctx.detail` report a bar and the piece in progress.
- **Quit**: `/api/quit`, Ctrl+C and SIGTERM end in `App.stop`: nothing new starts, waiting jobs drop, the running one gets a few seconds.
- **API**: `GET /api/jobs`, `GET /api/job?id=&since=`, `POST /api/job/cancel`; the page polls while anything is active.

## Files, weeks and layout
- **Weeks**: `domain.weeks.week_for` decides a file's week: a week token in the file or activity name, a leading lecture number (placing new files only),
  "Week N" in the section name, the section index. Once a file is in a `Week N` folder, that folder wins (`week_of_path`) for the Tracker and the planner.
- **Layout** (`services/layout.py`): mkdir, rename, rmdir, move, undo, subdivide (plan then execute), the allocation view. Moves rewrite `files.rel_path`,
  `notes_manifest.rel`, `file_targets.folder_rel` and pending destinations, so sync sees no missing file. Module folders are protected. Previews are fetched
  into `<home>/tmp/preview/`, returned, and deleted in `finally`.
- **Courses/years**: a course is tracked when a top-level folder starts with its module code, or via the `course_folders` setting (`App.add_course`).
  `domain/years.py` lists module folders directly in the study folder and in year folders; `courses.folder_rel` may be `Y1/Name`. `sync.follow_root` rewrites
  every stored path when the study folder moves a level.
- **Ordering**: natural sort (`tree.natural_key`; `natCmp`/`pathCmp` in core.js), folders first.
- **Front end**: `Selectable` (core.js) is the only selection code (`data-sel` rows, `data-group` headings). `files.js` holds the shared actions (one list feeds the
  bar, the menu and the keys); `organise.js` is the Files view and draws the arrows into one SVG from `/api/alloc` data (`drawArrows`), redrawn on a
  `requestAnimationFrame` after anything that moves rows. `style.css` starts with tokens (colours, corners, type scale); nothing below uses a literal.

## Read-models
Tracker (`services/tracker.py`: weeks by `week_of`; numerator = `reviewed`; Audio files are not notes), Digest (since the last "Mark as seen"), Calendar
(deadlines plus your events, max 400 days), Editor (`services/editor.py`: conflict-checked saves, `Conflict` → 409; raw audio types served for playback).

## The AI layer
`services/ai.py` holds every LLM use (state, prompts, notes plan/job, `chat`); `web/server.py` exposes them under `/api/ai/*`. The database lock is never held
during a model call.

- **A model per task**: `llm.providers.task_config(llm, task)` lays `llm.tasks.<task>` over the top-level `llm` keys; `make_provider(..., task=)` builds from
  that. Tasks: `notes`, `guide`, `audio_script`, `chat`, `ask`. `AI.provider(task)` is the only way services get a provider, and a run may use two models.
  Providers: `claude`, `claude_cli`, `openai_compat`, `cli` (any command; no shell; empty working folder; token counts estimated). Each has `remote` and
  `where`; `AI.describe` is the `target` that plans and answers carry (`/api/ai/target` reads config and calls nothing).
- **The confirm**: nothing is sent before one that names the model and says where the text goes: the Create dialog lists the plan's targets; chat-style sends
  go through `confirmSend` (core.js), once per model and destination per tab; `modelLine` is the one formatter.
- **The model table**: `config.model_scopes()` yields the default and the tasks; each has five `FIELDS` marked `table`, validated by `config.update`, shown by
  `modelTable` (settings.js) from `App.model_rows`.
- **Usage** is data (`services/usage.summary`), shown only by `usageChip` (ai.js).
- **Plans**: `AI.plan` returns editable jobs keyed `kind|source_rel`; `notes_job(select=…)` runs only those. Coursework notes end with a
  `<!-- deadlines: [...] -->` line that `AI.save_deadlines` turns into calendar events.
- **Notes per week**: `planner.build_plan` groups lecture and workshop-summary sources by week (path, file name, lecture number, `week_hint` from Moodle's
  section); one job per (kind, week), key `kind|week:N`, output `Notes/Lectures/Week NN.md`, front matter `week:` and `sources:`. Files without a week, code
  stubs and coursework stay one per file. **Per category** (`group="term"`): one `category_notes` job per category (`Notes/Lectures/Lectures - all weeks.md`),
  from the weekly notes when each is up to date (by `input_hash`), else from the files in parts with `category_notes_merge`.
- **Text extraction**: `notes.extract.extract_info` is the only PDF reader and is an internal step, cached in `<home>/cache/text/` by (path, size, mtime) and
  pruned after 120 days, so notes, questions and the assistant share one extraction.
- **Audio** (`services/audio.py`, `tts/providers.py`): `make_engine` gives a `ContainerEngine` (OpenAI-style `/audio/speech` at `tts.base_url` or
  `$TTS_BASE_URL`) or an `InProcessEngine` (`kokoro` + `soundfile`); `auto` tries the container, then in-process, else "Voice: not set up". `script_job` (task
  `audio_script`, section by section) writes `Notes/Audio/<name> - script.md`; `speak_job` cuts it into pieces of ≤1500 characters by paragraph, caches each
  piece (resume after cancel) and joins them. Both follow the manifest rules (new, kept, overwrite, refresh). The time estimate is audio minutes × a per-engine
  factor (mean of the last 20 runs, `tts_factor`). Shared flow: `audioGuide` in core.js; paths come from each page so the `LLM_ALLOW` scan holds.
- **Study** (`editor.js`, route `#/edit/<rel>`): four sections `secs[0..3]` each `{tabs, on}`, the shared store `App.S.docs`, splits kept in `sessionStorage`;
  `show(rel, side, at)` is the only way a file enters a section. The quick menu asks `/api/ai/week?rel=` about the focused file (no model) and offers one job
  each, planned through `/api/ai/plan`, confirmed, run through `/api/ai/notes`. The assistant posts to `/api/ai/chat` with the conversation, the files on screen
  and what you added; `AI.chat` reads through the text cache, caps the context at `notes.max_input_tokens` and returns what it used.
- **Setup** (`services/setup.py`): saves the address and folder, hands out the sign-in link, verifies the pasted `moodlemobile://token=` address with one call
  before saving, stores or removes an API key and a Claude token. `config.FIELDS` describes the editable options; `config.update` validates, merges into
  `config.json` (unknown keys kept) and applies live.
- **Folder picker** (`services/folders.py`, `GET /api/fs/dirs`): folder names only, no symlinks, only inside `folders.roots()` (`MOODLE_APP_BROWSE_ROOTS`,
  else `/study` and `/projects` in the container, else the home folder).
- **Connections** (`App.connections`): one entry per connector (`moodle`, `folder`, `model`, `voice`, `calendar`) with a state (`ok`, `warn`, `todo`, `off`),
  a summary and details; never a token.

## Chat (`services/chat.py`)
Conversations are JSON under `<home>/chat/sessions/`, extra project folders in `<home>/chat/folders.json`. A conversation has an `engine`, chosen on creation
(else `default_engine()`: `chat.engine`; `auto` = Claude Code when `find_claude_cli` or `llm.executable` finds it, else `model`; older files are `claude_code`).
- **Claude Code**: a message runs `claude -p --output-format stream-json --verbose --include-partial-messages` in the project folder (prompt on stdin, `--tools`
  and `--allowedTools` from the mode, `--permission-mode dontAsk`, `--strict-mcp-config`, `--resume <session>` after the first answer). `Turn` folds the stream
  into one message (text parts streamed, tool parts completed by their result, tokens and cost from `result`). The page polls `/api/chat/get` while `running`.
  Stop sends SIGTERM to the process group; a session the CLI no longer knows is retried once without `--resume`; `rate_limit_event` updates the plan limits and
  `limits_problem` refuses a message past `llm.stop_at`. Models are Claude models only (`_model`).
- **Model chat**: `_send_model` sends the history, the conversation's `rels` (≤20 study-folder files; an added folder is refused) and the message to `AI.chat`
  (task `chat`) in a thread. A model call cannot be interrupted: Stop (`Chat.stopped`) drops the answer when it arrives. `state()` returns the default engine,
  the chat task's target (for `confirmSend`) and `suggest_claude`.
- **Claude token**: `Setup.save_claude_token` stores a `claude setup-token` token in `<home>/.claude_token` (0600) and sets `CLAUDE_CODE_OAUTH_TOKEN` in the app's
  environment so every `claude` it starts (chat, notes via `claude_cli`) signs in with it; a token from `.env` is never overwritten or removed. It is never
  returned by the API, written to `config.json`, saved in a conversation or put on a command line. `/api/setup/claude-test` (Settings only, in `LLM_ALLOW`) is
  `Chat.test_claude`: one tool-less `claude -p` call in an empty folder that returns the command's real error.
Tests use `tests/fake_claude.py`, `tests/fake_cli.py` and `tests/mock_tts.py`. Quitting stops running answers.

## Container (`Dockerfile`, `compose.yaml`)
The image installs the package with `[pdf]` and, unless `INSTALL_CLAUDE=0`, Claude Code for the user `app`. Three variables are the app's only container hooks:
`MOODLE_APP_BIND`, `MOODLE_APP_STUDY` (the default `dest_root`) and `MOODLE_APP_CONTAINER` (trash into the data folder). compose publishes the port as
`127.0.0.1:PORT:PORT`, mounts the study folder, `data/` (`MOODLE_APP_HOME=/data`), `~/.claude` and a projects folder, drops all capabilities, sets
`TTS_BASE_URL=http://kokoro:8880/v1` and reads secrets from `.env` at run time. `kokoro` (profile `voice`) publishes no port. `tests/unit/test_container.py`
checks these properties.

## UI text and seams
`tests/unit/test_ui_text.py` fails on a string literal over 140 characters in a page script and on an intro paragraph over 110; longer explanations go into a
`title` tooltip or Help. Seams for later (conventions, not yet interfaces): `moodle/fetch.py` (another LMS as a sibling module), `services/ics.py` (a CalDAV sink),
`host/bridge.py` (Finder/Explorer/container differences), `llm/providers.py` and `tts/providers.py` (a provider is a class plus a branch in its factory).
