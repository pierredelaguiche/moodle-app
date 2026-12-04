# Architecture

Python standard library only in the core (heavy dependencies live in extras `[pdf]`, `[audio]` or containers), SQLite, and a plain JS front end with
Preact for some pages and no build step. Read this before changing a layer.

## Layers
Keep dependencies flowing from entry points through use cases to domain rules and infrastructure adapters. This keeps
each part testable and replaceable.

- **Entry points:** `cli.py` handles commands. `web/server.py` handles HTTP and access control, then delegates to
  `web/app.py`; `web/jobs.py` runs background work.
- **Web UI:** `web/static/` is plain JavaScript that calls the JSON API.
- **Use cases:** `services/` implements synchronization, file handling, notes, AI, audio, chat, setup, tracking,
  calendar, editing, and related workflows. Services receive their dependencies through `services/context.py` (`Ctx`).
- **Domain rules:** `domain/` contains classification, duplicate detection, week/year handling, and other rules. It
  reads study-folder data but does not own application state.
- **Moodle integration:** `moodle/` owns Moodle network access: the client, authentication, fetching, and probing.
- **AI and audio:** `notes/` plans and prepares study material; `llm/` and `tts/` provide model and voice integrations.
  Their provider modules are the only code that sends content to those services. `notes/pages.py` identifies weak PDF
  pages; images are sent only through `Provider.describe_image`.
- **Persistence:** `db/` owns SQLite connections, migrations, and repositories; it is the only layer that issues SQL.
- **Platform and configuration:** `config.py` owns settings and app-data paths. `host/` wraps OS-specific behavior such
  as moving files to the trash. `process_lock.py` coordinates stateful operations across app processes.

`services/context.py` (`Ctx`) carries settings, the connection, the Moodle client, a logger, a clock, and the job hooks `check`, `progress`, `detail`, so tests
can inject fakes. Source files stay free of explanatory comments and docstrings; this document is the maintained record of the system design. New behaviour
gets a config key with a default. Secrets never go in `config.json`, the image or the repo (key files mode 0600, the environment, or a git-ignored `.env`).

## Finding the Moodle address (`moodle/site.py`)
`find(text)` turns whatever someone types into the site's real address. `clean` adds `https://`, lower-cases the host and cuts the path at the
first known Moodle segment (`/my`, `/course`, `/login`, …), so a Moodle in a subfolder keeps its folder. `candidates` tries, in order: an alias
(from `moodle/sites.json`, the list of known universities, plus `site_aliases` from config.json, for portals that are not Moodle), the cleaned address, the host alone, then `moodle.`,
`modules.` and `vle.` under the university's domain (`ac.uk`-style suffixes kept). Each candidate is asked for `tool_mobile_get_public_config`
through `/lib/ajax/service-nologin.php`, which needs no sign-in; the first answer wins and its `httpswwwroot` is saved, so redirects and
subfolders come out right. The answer also says how people sign in (`typeoflogin`: 1 password, otherwise browser or SSO) and whether apps are
allowed. `Setup.save_places` and the Settings route call it outside the app lock. `sites.json` holds one entry per university (`id`, `name`,
`lms`, `url`, `aliases`) and a `default` whose address is the example shown in the setup field; only `lms: moodle` entries are read today.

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
| `deadlines` | stable id `course:cmid:kind`; your `hidden/done/note` survive syncs; `seq` bumps on a moved date; `status` open, submitted, graded or unavailable |
| `announcements` | news-forum posts (HTML stored, shown as text), `read` flag |
| `runs`, `changes` | history |
| `notes_manifest` | generated files the tool owns, with hashes that protect your edits |
| `reviewed`, `events`, `file_targets`, `todos` | studied files; your calendar entries; where you want a pending file; (`todos`: schema only) |

**Deadline state** has one definition, `domain/deadlines.py`: `finished` (ticked, submitted or graded) and `overdue` (not done, status `open`,
not gone, not hidden, due in the last `OVERDUE_WINDOW`), with `OVERDUE_SQL` for the badge count. The deadline list, badge, digest, calendar and
CLI use it. Sync sets `status`: assignments from `mod_assign_get_submission_status`; recent quizzes become `submitted` when
`mod_quiz_get_user_attempts` returns a finished attempt; an assignment, quiz or event whose activity Moodle marks `uservisible: false`
(`activities.available`, schema v6) becomes `unavailable`, and `open` again once Moodle opens it. Twins (same course, kind, title and due time,
different cmid) share `done` and `hidden`: `App.set_deadline` writes all of them and a new twin inherits them in `Deadlines.put`.

**Behaviour that must not change** (tests in `tests/unit/test_files.py`): only ticked files download and ignored ones stay ignored; every file has a stable
key (`course:cmid:filepath+filename`); a copy anywhere in the module is matched before a file counts as new; a tracked file you moved is followed; layout
is `<Module>/<Category>/<file>` by first keyword hit; `Week NN/` folders form at the threshold and a category already divided by weeks takes every new file
into its week; updated files archive the old copy in `_old_versions/`; the web rules below.

## Web layer
| Part | Where | Knows about |
|---|---|---|
| Front end | `web/static/` (`core.js` helpers, router, selection, jobs; one file per page; Preact islands in `ui/`) | `/api/*` JSON only |
| HTTP | `web/server.py` (`Handler`, `make_server`, `run`) | requests, access rules, routing to `App` |
| Backend | `web/app.py` (`App`), `web/jobs.py`, the services | no HTTP |

Access rules: localhost only (in Docker `STUDYHALL_BIND`, published on 127.0.0.1), a per-run token, a Host check, paths confined to the study folder, delete =
one regular file to the trash. The DOM helper sets `textContent` only, never `innerHTML`. The CSP is strict (own scripts and styles; `blob:` only for
previews; `media-src 'self' blob:` for audio). `/static/<name>.js|css`, `/static/vendor/<name>.js` and `/static/ui/[<dir>/]<name>.js` are whitelisted by pattern; every `/api/*` call needs the token.
A POST reads its body (up to 1 MB) before any check, so a refusal still reaches the client: on Windows, closing a socket with unread data resets
the connection and the client sees an abort instead of the 403. A larger body closes the connection after the reply.
Start-up: `run` refuses a port something answers on, listens, prints the address, then queues the first check as a normal job; `App.refresh` gives up the
lock while a Moodle request is in flight, so reads are answered during a check.

**Model endpoints** are allowed per page: `Handler.LLM_ALLOW` lists every path that can reach a model or voice engine and the pages (`X-Page`) that may call
it; the server refuses other pairs, and a unit test checks the table and that no script names a path its page may not call. `/api/chat/*` needs `X-Page: chat`.

## Front end: Preact islands

**Why.** Pages drawn by hand rebuilt whole subtrees after every change (the Files trees on each reload, every Study tile and its textarea on each tab
click, every assistant answer and its KaTeX on each message) and kept extra state to undo the damage (stale-load counters, focus restore after a redraw).
Three parts now redraw from shared state with Preact; the rest stays plain JS.

- **Vendored, no build step.** `web/static/vendor/`: `preact.js` (Preact 11.2.0, `dist/preact.mjs`), `hooks.js` (`preact/hooks` 11.2.0,
  `hooks/dist/hooks.mjs`, its one import rewritten from `"preact"` to `"./preact.js"`), `htm.js` (htm 3.1.1, `dist/htm.mjs`), with
  `LICENSE-preact.txt` (MIT) and `LICENSE-htm.txt` (Apache-2.0). Only change besides that import: the `sourceMappingURL` line is dropped. Tarballs
  matched npm's published sha512. To upgrade, repeat those steps and update the versions here. No npm, bundler or CDN at runtime.
- **CSP unchanged.** Modules load as `<script type="module" src>` under `script-src 'self'`; htm parses templates without `eval`, and style props are
  set through the CSSOM. `tests/unit/test_web.py` checks every module is served, imports only relative files and uses no `eval`.
- **Requests.** A page load fetches about 30 scripts, so the server's listen backlog is 64 (`server.Server`), not the default 5.
- **Load order.** Classic scripts (`store.js`, `core.js`, the pages) run first; modules (`ui/*/index.js`, then `main.js`) run after parsing, in
  order, so `boot()` starts once every component is registered on `App.ui`.
- **Bridge** (`core.js`): `mountPreact(el, Component, props)` renders into `el` and returns the cleanup; `unmountPreact(el)`. A Preact page is a normal
  `App.pages` entry whose `mount` returns that cleanup, so the router treats it like a plain page.
- **Store** (`store.js`): `Store.get/set/update/subscribe(key)` and `Store.load(key, fetch)`, which drops a response older than the latest request.
  Keys: `jobs` (list, starting, unseen, flash, soon, flows; written by `Jobs.draw`), `badges` (`refreshBadges`), `route` (`render`), `files`
  (`{A, T}` from `/api/alloc` and `/api/tree`), `study.side`, `study.tiles`, `study.thread` (redraw counters). Network results only write to the
  store; components read it with `useStore(key)` (`ui/lib.js`). Plain pages keep `Jobs.watchers` and `App.listeners`.
- **Layout.** `ui/lib.js` (`html`, hooks, `useStore`, `useEvent`, `memo`, `Icon`), `ui/sidebar/` (nav, activity line, sync box), `ui/files/`
  (`model.js` pure data, `trees.js`, `arrows.js`, `actions.js` menus, keys and drag, `page.js`), `ui/study/` (`side.js`, `tiles.js`, `thread.js`).
  Components keep the old ids and classes, so CSS and the browser tests did not change.
- **Files.** Trees are memoised per branch on their open-state signature, so a toggle re-renders one branch. Selection stays in `Selectable`
  (rows render their own `.selbox`); after a render that changed rows, `sync()` re-applies the classes without moving the range anchor. Arrows are
  measured in a layout effect when rows, selection, hover or download flows change, and on scroll or `ResizeObserver`; row maps are cached per render.
- **Study.** `editor.js` keeps the state and actions (`App.Study`) and asks for redraws by key. The textarea, the preview and KaTeX stay imperative:
  `App.Study.body` builds them into a ref, keyed on the file, view mode and `d.rev` (bumped when text is replaced from outside the textarea), so a
  change in one tile no longer recreates the others. Thread answers are memoised, so a new message typesets only itself. Left plain: the assistant
  panel shell, context chips and quick menu (rebuilt rarely, small), the status bar, dialogs and the file creator.
- **Plain JS elsewhere.** Dashboard, AI, Tracker, Calendar, Deadlines, Announcements, Activity, Chat, Settings and Help are unchanged; convert one
  only when a measurement shows the same problems.
- **Adding a component.** Put it under `ui/<area>/`, import from `../lib.js`, write markup with `html`, register it on `App.ui` in that area's
  `index.js` (add the module tag in `index.html` if the area is new), mount it with `mountPreact`, and read shared data with `useStore`. UI text in
  templates is checked by `test_ui_text.py` like other literals.

## Jobs
Every long action is a `Job` (`web/jobs.py`) submitted through `App.start`; the request returns `{job: id}` at once.
- **Queue**: one at a time (one database connection); a new job waits. Downloads fetch in parallel inside their job (`sync.parallel_downloads`).
- **Order**: `USER` work before waiting `BACKGROUND` checks; a second check joins the waiting one (`coalesce`). A `USER` job submitted while a
  `BACKGROUND` check runs makes that check raise `Yielded` (a `Cancelled`) at its next `ctx.check()`; the runner puts it back in the queue, so it restarts
  after the user job. A sync therefore replaces `ctx.pending` per course (just before that course is reconciled) instead of clearing it first, so a
  paused check leaves the new-files list whole. A download job re-checks only files afterwards (`what={"files"}`).
- **Lock and network**: `App._idle_during_network` releases the app lock around each Moodle call, but only outside a transaction. Sync therefore makes
  every Moodle call before or between its writes, never inside one (submission and quiz-attempt lookups run before the deadline write;
  `tests/unit/test_sync.py` checks this), so pages stay responsive during a check.
- **Child processes**: `host/procs.py` starts commands in their own process group and ends the whole tree (`killpg`, or `taskkill /T` on Windows) on
  Stop or timeout, so a launcher's children cannot keep a pipe open.
- **Cancel**: services call `ctx.check()` at safe points (between courses, files, notes, audio pieces), raising `Cancelled`, a `BaseException` that `except
  Exception` blocks do not swallow; transactions roll back and runs close as not ok. `ctx.progress` and `ctx.detail` report a bar and the piece in progress.
- **Quit**: `/api/quit`, Ctrl+C and SIGTERM end in `App.stop`: nothing new starts, waiting jobs drop, the running one gets a few seconds.
- **API**: `GET /api/jobs`, `GET /api/job?id=&since=`, `POST /api/job/cancel`; the page polls while anything is active.
- **Items**: a job can carry per-item state (`Job.declare`/`Job.item`, `jobs.item()` from job code, `ctx.item` in services): `waiting`, `active`,
  `done`, `same`, `skipped`, `failed`, `cancelled`. Downloads and *place* declare their keys on submit (labels from `ctx.pending` or the file record);
  `FileService.download` marks a file `active` in the worker thread (`ctx.bind` carries the job there) and `done`/`same`/`failed` after placing it;
  keys Moodle no longer lists become `skipped`. Notes declare each output file in `planner.execute`. When a job ends, leftover `waiting`/`active`
  items become `skipped` (done), `cancelled` or `failed`; a paused check resets its items to `waiting`. `/api/jobs` sends counts plus the keys
  active now (`now`) and waiting (`waits`), at most 64 each; `/api/job` sends the whole `list`.
- **Cancel during a download**: the cancel check runs after each finished file is placed, so a file already fetched is kept; workers check before
  each fetch, so no new file starts after *Cancel*.
- **UI**: `Jobs.draw` (`core.js`) publishes the job list to the store (`jobs`); the sidebar line (`ui/sidebar/activity.js`) shows *Starting…* from the click until the server answers, then the running job and how many wait;
  it opens *Activity* (`#/history/<job id>`, `lists.js`), where each job is a row whose log loads incrementally (`since=`) while it is open.
  Arrows on the Files page come from `Jobs.flows()`: `now` keys of running download jobs animate, `waits` keys are dotted. `Jobs.run(start, tick,
  keys)` holds the keys as waiting from the click until the server lists the job, so the arrows react at once.

## Files, weeks and layout
- **Weeks**: `domain.weeks.week_for` decides a file's week: a week token in the file or activity name, a leading lecture number (placing new files only),
  "Week N" in the section name, the section index. Once a file is in a `Week N` folder, that folder wins (`week_of_path`) for the Tracker and the planner.
- **Layout** (`services/layout.py`): mkdir, rename, rmdir, move, undo, subdivide (plan then execute), the allocation view. Moves rewrite `files.rel_path`,
  `notes_manifest.rel`, `file_targets.folder_rel` and pending destinations, so sync sees no missing file. Module folders are protected. Previews are fetched
  into `<home>/tmp/preview/`, returned, and deleted in `finally`.
- **Organization** (`services/organization.py`, `domain/organization.py`): precedence is explicit per-file destination (`file_destinations`) > course
  override (`course_organization`) > global `organization.*` > built-in default. `auto`/`existing` resolve only from the course's existing week folders
  (`existing_layout`); otherwise `existing` is `flat` and `auto` uses the built-in `category` layout (category folders, then `week_folders` threshold/divided-folder week subfolders in
  `files.reconcile`). `infer_layout` also reads Moodle section names, but that result is a per-course suggestion the user accepts, never applied silently.
  `services/reorganize.py` reorganizes files already on disk (Files › Organize). `plan_paths` turns selected paths (none means every module) into one
  `plan` per followed course they touch; a path inside a module becomes that plan's `scope`, a path above it plans the whole module, and paths in no
  module come back as `outside`. `apply_all` applies the plans in order and undoes the earlier ones if one fails. `plan` walks every file in the module
  folder, or only under its `scope` (skipping `_skip_dir`
  folders, dot files and symlinks) and places it: a tracked record through `organization._folder_for`; an untracked file whose `name_key` matches a Moodle
  record through that record's section and activity; any other file by `_own_place`, which reads a week and a category from its name and folder path and
  leaves it in place (`placed: false`) when the layout needs what it cannot find. Folder renames come first (`_folder_renames`, bottom-up), and file moves
  are expressed in post-rename paths. Collisions are flagged and unticked. `_emptied` lists folders whose files all leave. `apply` recomputes the plan,
  refuses stale folder renames or unknown sources, keeps every target inside the module folder with `safe_name` parts, runs `Layout.rename_dirs`, then
  `Layout.move_plan` (validated first, rolled back on failure; Undo restores paths and explicit destinations), then `Layout.rmdir` on the emptied folders.
  Undo needs no record of removed folders: moving a file back recreates its parent. In the browser, `useOrganize` in `ui/files/organize.js` holds the
  plan; the page renders its header tools (`OrganizeTools`) and pane (`OrganizePane`) in the same grid as Download, where a second splitter in column 4
  shares the saved `fsplit` ratio. Expand and Collapse are stateless (`stepLevels` in `ui/files/trees.js` reads the open folders from the DOM), and
  `fitLevels` picks the plan pane's first depth from the row height and pane height. The Download trees render a folder's children only while
  it is open; the first view opens years and courses (`defaultOpen`), arrows from files in closed groups start at the nearest open group
  (`leftModel().up`), and job progress reloads at most every 3 s. Open sets persist in `localStorage` (`oL`, `oR`). Focus scopes the Moodle list,
  the header counts and buttons (`inFocus`) and Organize (plan the focused folder; *Plan all modules* is hidden). A plan row edited
  by the menu, the pencil or a drop gets `kind: edit`; `apply` accepts a source the plan did not list when it is a real file inside the module. It builds one after-tree per module from the
  `/api/tree` snapshot (`afterTree`: folder renames by original path, ticked rows to their target, emptied folders dropped) and `OrgArrows` draws
  from each moved row's `data-now` in the folder tree (or its nearest open ancestor) to its row in the plan tree; a `MutationObserver` on the folder tree
  redraws when folders open or close. `suggest` sends only unplaced file paths (relative to the module) and
  folder names to the `ask` task model and keeps an answer only if it stays inside the module, uses safe names and keeps the extension; the route is in
  `Handler.LLM_ALLOW` for the `files` page. `domain.util.safe_name` suffixes Windows-reserved device names; `layout.clean_name` rejects them.
  Name styles (`organization.folder_style`, `organization.file_style`; `domain/naming.py`) shape the folder parts `destination` builds and the downloaded file
  name; `_existing` reuses a folder whose `name_key` matches, so a style never creates a near-duplicate.
  Case-only renames go through a temporary name (`Layout._move_exact`) so they work on case-insensitive disks.
  `_folder_renames` also maps folders matching `WEEK_DIR` to `week_label(n, week_naming)` (skipped for `existing`), so `week_3` and `Week 03` never
  coexist. Global categories: once `organization.categories` is saved, `Settings.categories` returns it as is (`own_categories`); otherwise built-ins
  plus `keywords`.
- **Display preferences** (`core.js` `pref`/`setPref`): theme, accent, text size, motion and start page live in `localStorage` and are applied as
  `data-*` attributes on `<html>` that override the design tokens; they are per browser by design and never reach the server.
- **Colour model** (`style.css` top, inside `@supports (color: oklch(from red l c h))`): three inputs drive every colour token. `--hue` is the chosen
  colour (a preset via `data-accent`, or a custom hex set with `style.setProperty`, which CSP allows), `--tint` is 0 to 12% (the *Tint* slider × 0.12)
  and `--hue2` is the gradient's second colour (`data-wash`). `--accent` is `--hue` clamped by relative colour syntax (lightness ≤ .56 on light, ≥ .76
  on dark) so text on it stays readable for any pick. Surfaces, lines and muted text are the neutral `--n-*` tokens mixed `in oklab` with a tone
  of the hue, each at its own multiple of `--tint` (lines most, raised surfaces least), so one slider moves the whole theme together; oklab, not oklch,
  because hue interpolation from a near-grey would keep the grey's hue. Selection and accent backgrounds mix the accent into `--raise`. At tint 0 the
  derived tokens are within a shade of the old fixed palette. Browsers without relative colour syntax keep the fixed blue tokens above the block.
- **Courses/years**: a course is tracked when a top-level folder starts with its module code, or via the `course_folders` setting (`App.add_course`).
  `domain/years.py` lists module folders directly in the study folder and in year folders; `courses.folder_rel` may be `Y1/Name`. `sync.follow_root` rewrites
  every stored path when the study folder moves a level.
- **Ordering**: natural sort (`tree.natural_key`; `natCmp`/`pathCmp` in core.js), folders first.
- **Front end**: `Selectable` (core.js) is the only selection code (`data-sel` rows, `data-group` headings). `files.js` holds the shared actions (one list feeds the
  bar, the menu and the keys); the Files view is a Preact island (`ui/files/`, see *Front end: Preact islands*) that draws the arrows into one SVG
  from `/api/alloc` data. `style.css` starts with tokens (colours, corners, type scale); nothing below uses a literal.
  `#main` scrolls with a stable scrollbar gutter so re-renders never shift the page; full-window pages (Study, Chat, Files on wide screens) are made
  non-scrolling in CSS (`#main:has(...)`), never by page code setting styles. Files panes fit their content up to the window height. The Moodle pane
  groups each course by section number either way; `files.group_by` (sent as `group_by` in `/api/alloc`) only picks the heading (`section`: the
  section's name; `week`: `Week N` with the name beside it), so group ids (`w:<course>:<section>`), open state, counts and arrows do not depend on it. The pane divider sets `--l`/`--r` on `.org` (ratio in `localStorage.fsplit`, each pane at least 380 px).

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
- **The model table**: `config.model_scopes()` yields the default and the tasks; each has eight `FIELDS` marked `table` (provider, model, server address, command, local, timeout, thinking, cap_output), validated by `config.update`, shown by
  `modelTable` (settings.js) from `App.model_rows`.
- **Usage** is data (`services/usage.summary`), shown only by `usageChip` (ai.js).
- **Plans**: `AI.plan` returns editable jobs keyed `kind|source_rel`; `notes_job(select=…)` runs only those. Coursework notes end with a
  `<!-- deadlines: [...] -->` line that `AI.save_deadlines` turns into calendar events.
- **Notes per week**: `planner.build_plan` groups lecture and workshop-summary sources by week (path, file name, lecture number, `week_hint` from Moodle's
  section); one job per (kind, week), key `kind|week:N`, output `Notes/Lectures/Week NN.md` by default, with front matter `week:` and `sources:`. The
  `notes.format` setting can opt into standalone `.tex` notes with equivalent comment metadata. Files without a week, code stubs and coursework stay one per
  file. **Per category** (`group="term"`): one `category_notes` job per category, from weekly notes in the selected format when each is up to date (by
  `input_hash`), else from the files in parts with `category_notes_merge`. Study guides consume the selected note format; code stubs and audio scripts keep
  their own formats.
- **Text extraction**: `notes.extract.extract_info` is the only PDF reader and is an internal step, cached in `<home>/cache/text/` by (path, size, mtime) and
  pruned after 120 days, so notes, questions and the assistant share one extraction.
- **Audio** (`services/audio.py`, `tts/providers.py`): `make_engine` gives a `ContainerEngine` (OpenAI-style `/audio/speech` at `tts.base_url` or
  `$TTS_BASE_URL`) or an `InProcessEngine` (`kokoro` + `soundfile`); `auto` tries the container, then in-process, else "Voice: not set up". `script_job` (task
  `audio_script`, section by section) writes `Notes/Audio/<name> - script.md`; `speak_job` cuts it into pieces of ≤1500 characters by paragraph, caches each
  piece (resume after cancel) and joins them. Both follow the manifest rules (new, kept, overwrite, refresh). The time estimate is audio minutes × a per-engine
  factor (mean of the last 20 runs, `tts_factor`). Shared flow: `audioGuide` in core.js; paths come from each page so the `LLM_ALLOW` scan holds.
- **Study** (`editor.js` for state and actions, `ui/study/` for the side list, tiles and thread; route `#/edit/<rel>`): four sections `secs[0..3]` each `{tabs, on}`, the shared store `App.S.docs`, splits kept in `sessionStorage`;
  `show(rel, side, at)` is the only way a file enters a section. The quick menu asks `/api/ai/week?rel=` about the focused file (no model) and offers one job
  each, planned through `/api/ai/plan`, confirmed, run through `/api/ai/notes`. The assistant posts to `/api/ai/chat` with the conversation, the files on screen
  and what you added; `AI.chat` reads through the text cache, caps the context at `notes.max_input_tokens` and returns what it used.
- **Setup** (`services/setup.py`): saves the address and folder, hands out the sign-in link, verifies the pasted `moodlemobile://token=` address with one call
  before saving, stores or removes an API key and a Claude token. `config.FIELDS` describes the editable options; `config.update` validates, merges into
  `config.json` (unknown keys kept) and applies live.
- **Folder picker** (`services/folders.py`, `GET /api/fs/dirs`): folder names only, no symlinks, only inside `folders.roots()` (`STUDYHALL_BROWSE_ROOTS`,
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
`dest_root` is stored as a host path. In a container, `config.to_container` maps it through the mounts in `config.MOUNTS` (`/study` ← `STUDYHALL_STUDY_HOST`,
`/host` ← `STUDYHALL_HOME_HOST` when `compose.override.yaml` mounts `$HOME`), and `to_host` maps picked folders back before saving.
Compose requires `APP_DATA_DIR` and mounts that host directory at `/data`, the same app home used by native and `serve` modes. The database, WAL files,
settings and private credentials remain together; no database copy or project-local fallback is used. Set `STUDY_DIR` to the same host study folder used by
native mode; the container sees it at `/study`, while stored paths remain relative to that folder. Compose publishes the app only on `127.0.0.1`, drops
container capabilities, reads optional secrets from `.env`, and can start the optional Kokoro service with the `voice` profile. The app's process lock
coordinates migrations and file placement within one side. Across the VM boundary file locks do not hold: on Colima (virtiofs) `flock`/`lockf` taken
natively are invisible in the container, and simultaneous WAL writers corrupted the database in a test. So `process_lock.hold_writer` keeps a lease file
(`moodle-app.writer`: realm, pid, heartbeat every 5 s) in the app home; a process whose realm (`container`, or `native:<host>`) differs from a lease beaten
in the last 20 s refuses to start (`WriterBusy`). Same-realm processes share the lease and rely on the lock and SQLite. The lease is removed at exit.
`tests/unit/test_container.py` checks compose settings.

## Settings page (`web/static/settings.js`)
`config.FIELDS` rows are `(key, label, kind, group, help, extra)`; `extra` may set `card` (the card inside the group), `advanced` (inside that card's
*Advanced* part), `optional` (empty unsets), `restart`, `table`, `options`, `min`/`max`. Kinds: bool, int, float, choice, list, args, text, path, and
tribool (default/on/off, stored as absent/true/false). `config.PRESETS` are named sets of field changes, shown on Setup and applied as drafts.
The page keeps all changes as drafts: `edits` (fields), `medits` (model table) and `App.drafts` sources registered by other editors (organization.js
registers the global categories and rules and the open course; each has `count`, `save`, `discard`). One bar shows the count; *Save changes* posts
fields and model rows to `/api/settings`, then saves each source. Buttons that would redraw the organization editor are disabled while it has drafts.

## UI text and seams
`tests/unit/test_ui_text.py` fails on a string literal over 140 characters in a page script and on an intro paragraph over 110; longer explanations go into a
`title` tooltip or Help. Seams for later (conventions, not yet interfaces): `moodle/fetch.py` (another LMS as a sibling module), `services/ics.py` (a CalDAV sink),
`host/bridge.py` (Finder/Explorer/container differences), `llm/providers.py` and `tts/providers.py` (a provider is a class plus a branch in its factory).

## Portability (Windows)
Text that crosses a process boundary is UTF-8 explicitly (`encoding="utf-8", errors="replace"`), never the system code page; files that must keep their
line endings are written as bytes (editor, ICS). Paths shown to people or stored are `as_posix()`. Path objects compare case-insensitively on Windows, so
rename logic compares the normalised relative names, not `Path`s. Editor backups are named `<seconds>-<microseconds>-<name>`, strictly increasing per
file, so pruning keeps the newest even when the clock is coarse. On Windows `find_claude_cli` also looks for `claude.exe` and `claude.cmd`; the native
`claude.exe` is preferred, as a `.cmd` launcher can cut multi-line arguments such as the system prompt. Tests never use an installed `claude`
(`tests/unit/conftest.py` hides it); fakes are Python scripts behind a `.cmd` or shell launcher (`helpers.command`, `helpers.fake_command`).

```mermaid
%%{init: {"themeVariables": {"fontSize": "20px"}, "flowchart": {"curve": "linear"}}}%%
flowchart TD

subgraph group_entry["User entry points"]
  node_webui["Web interface"]
  node_http["Local HTTP server<br/>[server.py]"]
  node_backend["Web backend<br/>[app.py]"]
  node_cli["CLI commands<br/>[cli.py]"]
end

subgraph group_moodle["Moodle access"]
  node_moodle["Moodle service<br/>[client.py]"]
  node_fetch["Course data fetch<br/>[fetch.py]"]
end

subgraph group_organize["Course organization"]
  node_sync["Course synchronization<br/>[sync.py]"]
  node_fileops["File selection and download<br/>[files.py]"]
  node_layout["Study-folder layout<br/>[layout.py]"]
  node_tracker["Progress tracker<br/>[tracker.py]"]
  node_digest["Deadlines and announcements<br/>[digest.py]"]
  node_calendar["Calendar views<br/>[calendar.py]"]
  node_studyfiles[("Study-folder content")]
end

subgraph group_study["Study features"]
  node_notes["Notes generation<br/>[notes.py]"]
  node_planner["Generation planner<br/>[planner.py]"]
  node_extract["Course text extraction<br/>[extract.py]"]
  node_pages["Slide page reading<br/>[pages.py]"]
  node_prompts["Prompt templates<br/>[prompts.py]"]
  node_ai["AI features<br/>[ai.py]"]
  node_chat["Course chat<br/>[chat.py]"]
  node_audio["Audio guides<br/>[audio.py]"]
  node_llm["Model providers<br/>[providers.py]"]
  node_tts["Voice providers<br/>[providers.py]"]
end

subgraph group_platform["Local platform"]
  node_settings["Configuration<br/>[config.py]"]
  node_jobs["Background jobs<br/>[jobs.py]"]
  node_context["Service context<br/>[context.py]"]
  node_database[("SQLite records<br/>[repos.py]")]
end

node_user(("Student"))
node_model{{"Chosen model service"}}
node_voice{{"Chosen voice engine"}}

node_user -->|"uses"| node_webui
node_webui -->|"calls API"| node_http
node_http -->|"routes requests"| node_backend
node_user -->|"runs commands"| node_cli
node_cli -->|"loads settings"| node_settings
node_backend -->|"starts jobs"| node_jobs
node_jobs -->|"uses context"| node_context
node_context -->|"creates repositories"| node_database
node_settings -->|"stores app data"| node_database
node_backend -->|"refreshes courses"| node_sync
node_sync -->|"fetches course data"| node_fetch
node_fetch -->|"requests Moodle data"| node_moodle
node_sync -->|"coordinates files"| node_fileops
node_fileops -->|"downloads selected files"| node_moodle
node_fileops -->|"writes files"| node_studyfiles
node_backend -->|"serves progress"| node_tracker
node_backend -->|"serves summaries"| node_digest
node_backend -->|"serves calendar"| node_calendar
node_calendar -->|"reads progress"| node_tracker
node_backend -->|"routes AI actions"| node_ai
node_backend -->|"routes chat"| node_chat
node_ai -->|"creates notes"| node_notes
node_notes -->|"plans generation"| node_planner
node_planner -->|"extracts source text"| node_extract
node_planner -->|"reads slide pages"| node_pages
node_planner -->|"loads prompts"| node_prompts
node_ai -->|"requests completions"| node_llm
node_notes -->|"requests completions"| node_llm
node_chat -->|"requests completions"| node_llm
node_audio -->|"generates guide text"| node_llm
node_audio -->|"synthesizes speech"| node_tts
node_llm -.->|"sends prompts"| node_model
node_tts -.->|"sends audio text"| node_voice
node_backend -->|"organizes folders"| node_layout
node_layout -.->|"organizes content"| node_studyfiles

click node_webui "https://github.com/pierredelaguiche/studyhall/tree/main/src/studyhall/web/static"
click node_http "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/web/server.py"
click node_backend "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/web/app.py"
click node_cli "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/cli.py"
click node_settings "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/config.py"
click node_jobs "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/web/jobs.py"
click node_context "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/context.py"
click node_database "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/db/repos.py"
click node_moodle "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/moodle/client.py"
click node_fetch "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/moodle/fetch.py"
click node_sync "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/sync.py"
click node_fileops "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/files.py"
click node_layout "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/layout.py"
click node_tracker "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/tracker.py"
click node_digest "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/digest.py"
click node_calendar "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/calendar.py"
click node_notes "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/notes.py"
click node_planner "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/notes/planner.py"
click node_extract "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/notes/extract.py"
click node_pages "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/notes/pages.py"
click node_prompts "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/notes/prompts.py"
click node_ai "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/ai.py"
click node_chat "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/chat.py"
click node_audio "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/services/audio.py"
click node_llm "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/llm/providers.py"
click node_tts "https://github.com/pierredelaguiche/studyhall/blob/main/src/studyhall/tts/providers.py"

classDef toneNeutral fill:#f8fafc,stroke:#334155,stroke-width:2.5px,color:#0f172a
classDef toneBlue fill:#dbeafe,stroke:#2563eb,stroke-width:2.5px,color:#172554
classDef toneAmber fill:#fef3c7,stroke:#d97706,stroke-width:2.5px,color:#78350f
classDef toneMint fill:#dcfce7,stroke:#16a34a,stroke-width:2.5px,color:#14532d
classDef toneRose fill:#ffe4e6,stroke:#e11d48,stroke-width:2.5px,color:#881337
classDef toneIndigo fill:#e0e7ff,stroke:#4f46e5,stroke-width:2.5px,color:#312e81
classDef toneTeal fill:#ccfbf1,stroke:#0f766e,stroke-width:2.5px,color:#134e4a
class node_webui,node_http,node_backend,node_cli toneBlue
class node_moodle,node_fetch toneAmber
class node_sync,node_fileops,node_layout,node_tracker,node_digest,node_calendar,node_studyfiles toneMint
class node_notes,node_planner,node_extract,node_pages,node_prompts,node_ai,node_chat,node_audio,node_llm,node_tts toneRose
class node_settings,node_jobs,node_context,node_database,node_user,node_model,node_voice toneIndigo
linkStyle default stroke:#475569,stroke-width:2px
```

## The rename from moodle-app
The package, command, image and environment are `studyhall`. Old installs keep working without moving anything: `studyhall/__init__.py` copies each
`MOODLE_APP_*` variable to `STUDYHALL_*` when the new one is unset; `default_home()` uses an existing `moodle-app` folder when no `studyhall` folder
exists; `Settings.db_path` uses `moodle_app.db` when it exists and `studyhall.db` does not. Moving the folder would break a Docker `APP_DATA_DIR`
that points at the old path. The writer lease (`moodle-app.writer`), the lock file and the ICS event UIDs (`…@moodle-app`) keep their names so an
old and a new copy still exclude each other and calendar subscribers see no duplicates. `strip_front_matter` reads both note headers.

## Project page (`site/`)
Static HTML, CSS and one script, no build step, deployed to GitHub Pages by `.github/workflows/pages.yml` on pushes that touch `site/`. The scroll
demo (`site/demo.js`) is a drawing, not the app: it rebuilds two panes from data per step as an IntersectionObserver reports which step is in view,
and draws arrows between rows by `data-id`. Screenshots in `site/img` come from the test seed (`tests/ui_seed.py`), never from real courses.

## Desktop shell (`desktop/`)
A Tauri 2 app (Rust, `desktop/src-tauri/src/main.rs`) around the unchanged Python app. On start it shows `desktop/ui/index.html` and runs the
bundled server (`Resources/studyhall/studyhall serve --open none`, the PyInstaller folder; `STUDYHALL_SIDECAR` overrides the path) in its own
process group. `serve` prints `STUDYHALL_READY {"port", "url", "owned"}` when it listens (also when another copy already answers, with `owned`
false); the shell reads that line from stdout and navigates the window to the URL with its token. If the process ends first, the window shows its
last stderr lines. The main window's navigation and new-window hooks allow only `tauri:` and the server's own `127.0.0.1:<port>`; a Moodle
`…/admin/tool/mobile/launch.php` address opens the *Sign in to Moodle* window, anything else opens in the system browser. That window's navigation
hook stops at `moodlemobile://…`, POSTs it to `/api/setup/token` with the token and Host header like the page would (the passport from
`/api/setup/begin` is already pending), closes, and reloads the main window. On exit the shell sends SIGTERM to the server's process group, then
SIGKILL after 8 s; a server it did not start (`owned` false) is left running. The shell also sets `STUDYHALL_STOP_ON_EOF=1` and keeps the
server's stdin open: if the shell dies without quitting, stdin closes and `serve` shuts down cleanly (the watcher uses `os.read`, not a buffered
read). The shell quits when its server ends; *Stop Studyhall* in the shell navigates to `studyhall://quit`, which quits it even when it is attached to
a server it did not start. `serve` installs its SIGTERM handler before printing the ready line. `tauri-plugin-single-instance` focuses the open window on a second
launch. The mock Moodle (`tests/mock_moodle.py`) serves `launch.php` and a login link that redirects to a valid `moodlemobile://token=…`, so the
flow can be tried without a real account. `desktop/build.sh` builds the server folder and the app, and writes `LICENSE` and `THIRD-PARTY-NOTICES.txt` into it (`packaging/notices.py`:
the Python packages `studyhall[pdf,tls]` pulls in, Python itself and the Rust crates of the shell, each licence text once); `release.yml` runs it on macOS for the `.dmg`. With `dmg` in `--bundles` the script
builds only the app with Tauri and makes the `.dmg` with `dmgbuild` (`desktop/dmg/settings.py`, background `desktop/dmg/background.tiff`, 1x
and 2x): it writes Finder's window settings directly, where Tauri's AppleScript step lost the background on current macOS.
Packaged builds start from `packaging/launcher.py`, which calls `truststore.inject_into_ssl()`: a frozen Python's OpenSSL otherwise looks for
certificates at the build machine's path (`OPENSSLDIR`), so HTTPS fails on other computers. `status` prints which store is used.
The shell sets `STUDYHALL_DESKTOP=1` on the server, which `/api/setup` reports as `desktop`: the wizard then hides the paste steps (they stay
under a disclosure). A `launch.php` address with the fragment `#in-browser` (*Use my browser instead*) is not treated as sign-in, so it opens in
the system browser, where password-manager extensions work; the user pastes the `moodlemobile://` address back as in a browser. A refused token (`MoodleError.code` `invalidtoken` or `accessexception`) sets `App.signed_out`, shown in badges and
connections until the next good check or a new token; `signIn()` in core.js runs begin + `window.open` from the sidebar, Settings and Help.

## Add-ons (`services/addons.py`)
`Addons` (one per data folder, `addons.get(settings)`) installs, finds and removes optional parts. Installs run as the `addon` job; installer
scripts are fetched with urllib (any URL, `file://` in tests) and run with `sh` (PowerShell on Windows), output streamed to the job log.
- Claude Code: `addons.claude_installer` (Anthropic's script). Found by `llm.providers.find_claude_cli`; size is the resolved version folder.
  *Sign in* writes `<data>/addons/claude-sign-in.command` and opens it (macOS).
- Kokoro: uv (on PATH, else installed by `addons.uv_installer` into `addons/bin`), `uv venv --python 3.12 addons/kokoro`, `uv pip install`
  `addons.kokoro_packages`; Python goes to `addons/python`, the model to `addons/hf` (`HF_HOME`), so *Remove* deletes four folders. The install
  ends by starting the server once and making one sentence (downloads the model), then writes `.studyhall-ready`.
- The voice server is `tts/kokoro_server.py`, run with the add-on's Python in its own process group; it binds `127.0.0.1` port 0 and reports
  the port on its `KOKORO_READY <port>` line: `GET
  /v1/audio/voices`, `POST /v1/audio/speech` (WAV, or MP3 through `lameenc`), the same API as the Kokoro container, so `tts.ContainerEngine`
  talks to it. `Addons.voice_cfg` fills in its address when no voice server is configured (provider auto or container, no `TTS_BASE_URL`) and
  `addons.voice_autostart` is on, starting it on first use; `App.stop` and `atexit` stop it, and it runs with `--stop-on-eof` on a piped stdin so it
  also ends if the app dies. Connections shows it as ready without starting it.
- Local models: `llm.providers.local_servers` asks each `addons.local_servers` address (Ollama 11434, LM Studio 1234, llama.cpp 8080) for
  `/models`; the app bundles or commands in `APPS` say whether one is installed but not running. The Add-ons page shows them as one *Local AI* card.

## Setup wizard (`web/static/onboarding.js`)
`#/welcome` has four steps (University, Sign in, Study folder, Ready) over the existing `/api/setup` routes. On a bare launch the app opens it
whenever `/api/setup` says `complete` is false; this is server state, so a new data folder always gets the wizard (the old `guide.seen`
localStorage flag was per browser). *Skip for now* stores the data folder in localStorage `setup.skip`, so a skipped wizard stays closed
for that folder only. `signIn()` sends an unfinished setup to the right step. When the server stops (*Stop Studyhall* or lost
contact), the page calls `window.close()` and, where the browser refuses (tabs it did not open by script), replaces itself with a *stopped* page.

## Zip archives (`services/archives.py`)
`extracted(root, records, course_folders)` marks a Moodle `.zip` as extracted when a folder with its name sits beside the downloaded file or within
four levels of the course folder; the tree shows it as *Extracted* and counts it as downloaded. `extract(root, rel)` (job `extract`, `POST
/api/files/extract`) only reads a `.zip` inside the study folder, skips `__MACOSX` and `.DS_Store`, refuses absolute or `..` paths and archives
over `MAX_FILES` (20,000) or `MAX_BYTES` (4 GB), writes into a temporary folder and renames it into place (`name 2`, … on a collision).
`files.zip_extracted` (default on) turns the *Extracted* status off; `files.zip_search_depth` (0–10, default 4) sets how deep it looks.
