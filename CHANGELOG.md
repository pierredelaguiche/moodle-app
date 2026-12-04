# Changelog

## 2.0.0 beta 3
### App
- **Setup wizard.** A first launch (or any launch while setup is incomplete, as reported by `/api/setup`, not a per-browser flag) opens
  *Welcome* (`#/welcome`): University → Sign in → Study folder → Ready. Help's quick start is now a checklist that links to it; *Settings ›
  Guided setup…* opens it too.
- **Sign in with your password manager.** The Mac app's sign-in window cannot run browser extensions. The wizard offers *Use my browser instead*
  (Moodle opens in your default browser, where your password manager works; you paste the `moodlemobile://` address back) and a hint for app
  autofill (1Password: ⌘\). Needs the new Mac app build.
- **Local AI** in *Settings › Add-ons* is one card with a row each for Ollama, LM Studio and llama.cpp (`llama-server`, port 8080): running or
  not, *Use* a model, or a link to get it.
- **Stopping closes the tab.** *Stop Studyhall*, or the app going away, closes the browser tab when the browser allows it, and otherwise shows
  *Studyhall has stopped*.
- **Zip files.** A downloaded `.zip` whose folder of the same name exists (beside it, or up to four levels down in the course folder) shows as
  *Extracted* and counts as downloaded. *Extract here* (a job) unpacks a zip next to itself, refusing paths that leave the folder and archives over
  20,000 files or 4 GB, into a new folder (*name 2* if taken). New settings: `files.zip_extracted` (on) and `files.zip_search_depth` (4).
- The wizard's folder step suggests `~/Documents/Studyhall` and creates the folder if it is missing (`/api/setup/places` takes `create`;
  `/api/setup` returns `root_suggest`). The Claude Code add-on says it needs a paid Claude plan or an API key.
- **Changing the study folder needs no restart.**
- **Nothing left running.** Quitting the Mac app, or *Stop Studyhall*, ends the server, the Kokoro voice server and the window together; no crash
  report on quit. *Skip for now* in the wizard is remembered per data folder. Needs the new Mac app build.
- *Extract here* is offered for `.zip` files only.
- **Docs: Mac first launch** with `xattr -d com.apple.quarantine /Applications/Studyhall.app` as the first option.
- **Mac installer window.** The `.dmg` opens with a background that says to drag Studyhall into Applications, and how to open it the first time.
- **PDFs are read with pypdfium2** (PDFium; BSD-3-Clause / Apache-2.0) instead of PyMuPDF (AGPL), so every download is MIT with
  permissively licensed parts only. Text and slide pictures work as before; the Mac app is 49 MB instead of 122 MB. Installs from the code
  pick it up through `[pdf]` (`start.py` does this); PyMuPDF can then be removed with `pip uninstall pymupdf`.
- **Faster Files page.** Closed folders are no longer drawn until opened, downloads refresh the page at most every 3 seconds, and new
  folders start with courses open and weeks closed.
- **Focus applies everywhere.** With a folder focused, *Download all new*, *Ignore all new*, the counts and Organize cover only that folder
  (*Plan all modules* is hidden; plan the focused folder instead).
- **Fixed: "certificate verify failed" in the downloaded apps** (Mac app and ready-to-run folders): Moodle and online models could not be
  reached, and the Mac sign-in window stayed blank. The bundled Python looked for certificates in a folder that exists only on the build
  machine; packaged apps now use the system trust store (`truststore`, MIT, extra `[tls]`). `studyhall status` shows a `certificates:` line.
- **Licences.** MIT is declared in `pyproject.toml` (SPDX `license = "MIT"`, which also silences the setuptools warnings), the desktop
  manifests and the app bundle. The Mac app and the ready-to-run folders include `LICENSE` and `THIRD-PARTY-NOTICES.txt` (every bundled
  Python package, Python itself and each Rust crate, with licence texts), made by `packaging/notices.py`.
- **The Windows and Linux ready-to-run folders read PDFs** (notes from slides), like the Mac app. `studyhall status` shows a `pdf:` line
  saying whether PDF reading works.
- Rebuild Docker to get these (`docker compose up -d --build`).
- Zip paths use `/` on Windows too (they came back with `\` and did not match the file list).

### Known issues (to fix)
- **Mac app: *Use my browser instead* does not finish signing in.** After you log in, Moodle hands the key to a `moodlemobile://…`
  address that the browser usually shows only as an error, or not at all, so there is nothing to paste back. Use *Sign in to Moodle* (the
  app's own window) for now; password managers: their app autofill (1Password: ⌘\) or copy and paste.

### Docs
- Install steps for the unsigned Mac app cover macOS 15 and later (*System Settings › Privacy & Security › Open Anyway*; right-click ›
  *Open* no longer works there), and say how to see whether a Mac has Apple silicon. Also in the ready-to-run folder's `README.txt`.
- GUIDE: *If you get stuck*: which Mac you have, opening an unsigned app (macOS 15+: Privacy & Security › Open Anyway), a university not in
  the list, the study folder, browser sign-in, whether Moodle is changed, what AI costs, where files and settings live, updating and removing.
- GUIDE: *Getting started* follows the setup wizard, with light and dark screenshots; Local AI, zip files and stopping are described.
- GUIDE cut to a third of its length: short task steps first, power-user detail (models, config keys, optional parts, commands) in *Reference*.

## 2.0.0 beta 2
### Desktop app
- **Simpler Moodle sign-in.** *Help › Quick start* is three steps: choose your university (from a list, or paste any Moodle page) and study
  folder, *Sign in to Moodle*, fetch your files. In the desktop app the sign-in window catches the token; in a browser (`serve`, Docker) the paste
  steps sit under the sign-in button. The desktop shell sets `STUDYHALL_DESKTOP=1`; `/api/setup` reports it with `desktop`, `universities` and `pending`.
- **Sign in again.** When Moodle refuses the saved token (`invalidtoken`), the sidebar says *Moodle signed you out* with a *Sign in again* button, and
  the Moodle card in Settings offers the same (`signed_out` in `/api/badges` and `/api/connections`).
- **Settings › Add-ons** installs and removes optional parts, each with its status and size:
  - *Claude Code* through Anthropic's official installer (a job), then *Sign in…* (opens Terminal with `claude` on macOS) and *Test*.
  - *Kokoro voice*: uv, Python 3.12, Kokoro and its voice model in `<data folder>/addons` (about 1.2 GB). The app starts it as a local
    voice server (`tts/kokoro_server.py`, the same API as the Kokoro container) when audio is made and stops it when it quits. MP3 is made with
    `lameenc`, so ffmpeg is not needed. *Remove…* deletes the folder.
  - *Ollama* and *LM Studio* are found when they run (their `/v1/models`), with *Use* plus a model name to make one the default AI model, or a link to get them.
  - New config keys under `addons` (`claude_installer`, `uv_installer`, `kokoro_python`, `kokoro_packages`, `local_servers`) and the setting
    *Start the Kokoro add-on when needed* (`addons.voice_autostart`, on).
- If the desktop window is force-quit or crashes, its server now stops too (`STUDYHALL_STOP_ON_EOF`: `serve` stops when stdin closes).
- **Install docs for students.** The README starts with *Which one should I use?* (Mac app, ready-to-run folder, from the code, Docker),
  plain steps for each, and the technical parts under *For developers*. The guide has *Getting started* with screenshots; the optional-parts
  table moved there. On a Mac the steps now point to the python.org installer, not the Python that comes with macOS.
- **Mac download.** `release.yml` builds `studyhall-desktop-macos-arm64.dmg` (Apple silicon, unsigned) and attaches it to the draft release; the
  project page has a *Download for Mac* button.
- Rebuild Docker to get the new pages (`docker compose up -d --build`). Add-ons are for the Mac app and `serve`; Docker keeps its voice container.

## 2.0.0 beta 1
The first version meant for sharing: everything below and in 1.1.0 beta 1 works end to end, with rough edges.

### Desktop app (prototype, macOS)
- `desktop/`: a Tauri 2 window that starts the bundled app (the PyInstaller folder the release already builds) on a free port and shows it. *Open
  Moodle sign-in* opens a second window; when Moodle redirects to `moodlemobile://token=…` the window catches it, hands it to `/api/setup/token`
  and closes, so there is nothing to paste. Quitting stops the server and everything it started; a second launch focuses the open window. Build
  with `desktop/build.sh`. Unsigned. Tested on macOS with the mock Moodle; not yet with a real university login.
- `serve` prints `STUDYHALL_READY {"port", "url", "owned"}` once it listens, for programs that start it.

### Install
- **Finding your Moodle.** Type or paste any Moodle page, a known university's full name (*Lancaster University*; a town name alone is not enough), or the student portal; the app asks the site
  itself (Moodle's public, sign-in-free `tool_mobile_get_public_config`) and saves the real address, or says why it is not Moodle.
  Portals that are not Moodle map to it through `site_aliases` in config.json (known universities ship in `moodle/sites.json`). Settings checks the
  same way.
- Windows: a request refused for a missing token could end in *connection aborted* instead of the refusal; the server now reads
  the request before answering. This failed one unit test on the Windows CI.
- `start.py` updates pip inside `.venv` before installing. The Python that comes with macOS (3.9, pip 21.2) could not install the
  app at all ("setup.py or setup.cfg not found"); it now works.

### New name: Studyhall
- `moodle-app` is now **Studyhall**: package `studyhall`, command `studyhall` (`moodle-app` stays as an alias), Docker image and compose project
  `studyhall`, environment `STUDYHALL_*` (`MOODLE_APP_*` is still read). New installs keep data in a `studyhall` folder and `studyhall.db`; an
  existing `moodle-app` folder or `moodle_app.db` is used as it is, so a shared native and Docker data folder keeps working. The writer lease, lock
  file and calendar event IDs keep their old names, so running copies and calendar subscriptions are not disturbed. Notes made before the rename
  are still recognised. The importer for old moodle-tool folders (`services/legacy.py`) also reads the renamed files of its
  successor, [Coursekeep](https://github.com/pierredelaguiche/coursekeep). Rebuild Docker (`docker compose up -d --build`); the compose project name changed, so stop the old one first
  (`docker compose -p moodle-app down`).
- **Project page** at [pierredelaguiche.github.io/studyhall](https://pierredelaguiche.github.io/studyhall/): a scrolling demo of
  download and organize, screenshots and install steps. Source in `site/`, deployed by `.github/workflows/pages.yml`.

## 1.1.0 beta 1
### Organize
- **Files › Organize**, a second mode of the Files page. Your folders slide to the left and a planner takes the right: pick folders, make a plan,
  review it as the module's tree after the plan, with arrows from where each file is now, apply it, undo it in one step. It plans every file in the module folder, including files you added yourself (by week or keyword in the
  name or folder), renames folders and files to the name styles, flags conflicts and unplaced files, and removes folders the plan empties. An optional
  *Ask* step sends only the unplaced file names to your *Quick questions* model, after the usual confirm. New settings: `files.organize_own` and
  `files.organize_remove_empty` (both on).
- Organize uses the same layout as Download: the plan pane has the same header, the page header holds *Layout*, *Names* and *Apply*, and the
  splitter works in both modes with one saved width. Plan the folders or files you select (several modules at once), the focused folder, or every
  module; *Apply* and *Undo* cover them all. Change the plan like a download destination: right-click a file (*Change destination…*, *Type a
  path…*, *Keep where it is*, *Back to the plan*) or drag it onto a folder of the plan; files the plan left alone can be moved too. The Files page now always fills the window height. Rebuild Docker (`docker compose up -d --build`).
- *Settings › Organization* now only decides where downloads go. Its course preview is replaced by *Organize this course in Files*.

### Front end
- **Expand and Collapse, one level per press.** *Expand* opens the next level, *Collapse* closes the deepest open one, on both Files panes and
  the plan. The first view opens as many levels as fit without scrolling; after that the open folders are remembered (now across restarts).
- **Colours, Zen style.** *Settings › App › Appearance*: eight accent presets plus a custom colour, a *Tint* slider that carries the accent into
  backgrounds, lines, selection and muted text, and an optional *Gradient* with a second colour. Light and dark are both derived from the one colour.
  The default (blue, tint 0) looks as before. Static files only; Docker picks it up on rebuild (`docker compose up -d --build`).
- **The sidebar, the Files page and parts of Study now use Preact** (vendored, no build step, same strict CSP). They redraw from shared state
  (`store.js`) instead of rebuilding by hand. Looks and keys are unchanged. Rebuild Docker (`docker compose up -d --build`).
- Files with 2,000 Moodle files: reloading after a download or check takes about 120 ms instead of 280 ms; opening the page, toggling a group,
  filtering and selecting take as long as before.
- Study: switching tabs in one section no longer recreates the editors in the other sections, which lost their undo history. A new assistant answer
  no longer re-typesets every earlier one (the 13th message ran KaTeX 15 times instead of 375).
- The roadmap lists only planned work; what shipped is here in the changelog.

### Docker and optional parts
- **Claude Code is no longer in the Docker image by default** (`INSTALL_CLAUDE=0`; it added about 380 MB and most of the build time). If you use
  Claude Code, the native install uses your own `claude`; in Docker, notes and *Model chat* work with an API key or a model server. To keep it:
  `INSTALL_CLAUDE=1` in `.env`, then rebuild (`docker compose up -d --build`). The Chat page says so when it is missing in Docker.
- README *Optional parts*: what each extra needs and how to add it to the `start.py` install, including Kokoro's Python 3.10 to 3.12 limit, PyTorch,
  its first-use model download, and `ffmpeg` for MP3. The voice server can be started while the app runs.

### Deadlines
- **No more done deadlines showing as overdue.** A quiz you finished on Moodle now counts as submitted (`mod_quiz_get_user_attempts`). A quiz or
  activity Moodle does not open to you, such as another group's, is marked *Not for you* and is never overdue. Deadlines that look identical (same
  course, title and time) are ticked and hidden together, and a new look-alike inherits the tick.
- *Overdue* has one rule for the Deadlines list, the menu badge, the Dashboard, the Calendar and the CLI (the Calendar also marked hidden deadlines and
  ones older than 14 days). The badge says on hover whether it counts overdue (red) or due in the next 3 days (blue).
- Schema v6 (`activities.available`); runs on start. Rebuild Docker (`docker compose up -d --build`).

### Files
- The Moodle pane groups each course by Moodle section, titled with the section's own name in Moodle's order (*Section N* or *General* when unnamed).
  The previous *Week N* grouping is one setting away: *Settings › Sync and files › Group Moodle files by* (`files.group_by`: `section`, default, or
  `week`). Display only; download folders do not change. *Folders hidden in Files* moved into the same *Files page* card.

### Release and project
- Release workflow: a `v*` tag builds the wheel and sdist, double-click app folders for macOS, Windows and Linux (PyInstaller), and a draft GitHub
  release. Publishing to PyPI uses trusted publishing and stays off until the repository variable `PYPI_PUBLISH` is `true`.
- `SECURITY.md` (private vulnerability reporting), `CONTRIBUTING.md`, `docs/DATA-FLOW.md` and `docs/ACCESSIBILITY.md`.
- CI: unit tests run on Ubuntu 24.04 (26.04 has no Python 3.9); the compose check sets `APP_DATA_DIR` and checks compose refuses without it.
  Actions moved to their Node 24 releases (CI and release); pip downloads are cached, a newer push cancels the older run, every job has a time limit.
  Tests no longer use an installed Claude Code: they hide it and put a fake `claude` on `PATH`. `moodle-app ics --out` works on Python 3.9.
- Windows fixes: text sent to and read from `claude` and other commands is UTF-8 (was the system code page, which broke on characters such as
  ≤ or →); case-only renames of files (`Slides.pdf` → `slides.pdf`) are no longer skipped; the CLI and job log show `/` in paths; Settings shows the
  study folder as saved; `claude.exe`/`claude.cmd` are found in the usual install folders.
- Editor backups keep the 10 newest versions in order; names made in the same second could sort wrongly or, on Windows, overwrite each other.
- Test fakes are Python scripts behind a `.cmd` or shell launcher, so the chat tests now also run on Windows.
- Stopping a chat on Windows ends Claude Code and everything it started (the chat stayed *running* before); a model command that times out is ended
  the same way on every platform.

### Activity and background work
- **Pages no longer freeze during a Moodle check.** Quiz-attempt and submission lookups ran inside the deadline write and held the app's lock, so
  the menu badge and other requests waited for every lookup; all Moodle calls now happen outside database writes.
- **Download starts at once.** A Moodle check that is running pauses for your download (or any action you start) and starts again after it; the
  sidebar shows *Starting…* from the click. *Download all new* stays off while a download runs. After downloading, only files are checked again,
  not deadlines and announcements.
- **Activity page.** The sidebar line opens *Activity*: every process with its live log (saved files in green, problems in red) and *Cancel*, above
  the changes recent checks found. The *Processes* pop-up and the terminal inside the sidebar are gone.
- **Per-file progress.** Download and notes processes are numbered and count their files (*#2 · 5 downloads · 3 saved*); open one to see each file
  waiting, in progress, saved, skipped or failed. On the Files page an arrow animates only while its own file downloads and is dotted while it
  waits; leaving the page and coming back keeps this, since it now comes from the server. Needs `docker compose up -d --build`.
- **Cancel keeps finished files.** A file that had finished downloading when you pressed *Cancel* is now saved instead of thrown away, and no new
  file starts after it.

### Settings and organization
- Docker finds a study folder saved as a Mac path inside the `STUDY_DIR` mount, and saves picked folders as Mac paths, so native and Docker
  share one setting. When Docker cannot see the folder, *Settings › Connections* offers an opt-in home-folder mount (`compose.override.yaml`).
  The folder picker completes paths with Tab. Needs `docker compose up -d --build`.
- Files: *To place* is gone (it overlapped *New* and included ignored files); *Show* filters no longer overlap and default to New. Module headings say
  `3 new · 1 updated` instead of "to place". The divider between the Moodle and Your folders panes can be dragged, moved with arrow keys and reset by double-click.
- Settings are grouped by user goal, searchable, and use save/discard drafts with restart indicators. Setup links to the guided quick start; model selection
  now lives under AI and audio.
- New downloads use an automatic per-course folder layout, with global defaults and course overrides for week/category/Moodle/flat organization. Automatic keeps the
  category-folder default unless the course already has week folders; layouts inferred from Moodle sections are suggestions you accept per course. Explicit
  file destinations win. Windows-reserved names (`CON`, `aux.pdf`, `COM1`…) are made safe for downloads and rejected for folder names you type. Existing files are not moved by settings changes; a reviewable preview, collision checks, tracked apply and Undo are available.

- **Organize all modules**: one preview for every followed course (folder renames, moves into the layout, file renames), applied in one step with one Undo.
- **Name styles** for folders and files (Title Case, lower case, snake_case, Snake_Title, kebab-case, PascalCase, camelCase). New downloads follow them; an existing
  folder that differs only in style is reused; case-only renames work on macOS and Windows disks.
- **One save bar for all of Settings**: every change, including Organization categories, rules and course settings, waits in a single *N unsaved
  changes* bar (Discard, Save changes). Drafts in other sections are kept when you switch sections. Per-card and per-table save buttons are gone.
- Settings sections show cards with the common options first and an *Advanced* part for rare ones. Options that were `config.json`-only are now in the
  page: submission-status days, ignored course ids, week-folder categories, the notes input limit, the Claude command path, the API-key variable, the prompts
  folder, voice server address, model and design options, and per-task time limit, *Thinking* and *Answer cap* for servers and commands.
- **Presets** on Setup change several settings at once and list each change first. Search also finds per-task model options; *No setting matches* is a line
  under the search, not an empty page.
- Organize renames existing week folders (`week_3`, `Week 3`) to the *Week folder names* setting instead of creating a second folder, except in *Keep
  existing structure*.
- A saved Organization category list is used as it is: renaming or removing a built-in category no longer brings it back. A hand-written
  `organization.categories` in `config.json` that lists only some categories now replaces the built-in list; `keywords` still adds to it.
- **Settings › App** now holds appearance (theme, accent colour, text size, animations, menu, start page), startup options and About (version, copyable
  paths, welcome guide). The separate Appearance and About sections are gone; old links open App.

### Fixes and validation
- **Docker and native at once**: on Colima (virtiofs), file locks do not reach across the VM boundary, and simultaneous native and container writers
  corrupted the database in a test. The app now holds a writer lease in the data folder and refuses to start while the other side is running, with a
  message saying where. Rebuild the image (`docker compose up -d --build`).
- Validated for real: Claude Code (signed-in CLI) and the Kokoro voice, natively and from the container. Kokoro needs more than the 2 GB Colima gives by
  default; give the VM at least 4 GB (`colima start --memory 4`).
- Accessibility: the Deadlines filter and the selectable lists on Tracker and Announcements have names. A browser test audits every page.
- Deadlines: a ticked deadline is no longer *Overdue*; the list, Dashboard and badge share one 14-day overdue window, so every counted item can be ticked.
- *Keep existing structure* saves new files flat when there are no week folders (it behaved like Automatic).
- Study's *Replace file* disables as soon as the source text changes.
- Settings: help lines say only what each control does; one search field in the content column; labels, fields and help on one grid; *Voice engine* labelled.
- Layout: no sideways jump when a page re-renders (stable scrollbar gutter); Files panes fit their content instead of filling the window; Study and Chat
  reach the window edge; month labels in the calendar align with the day numbers; the AI chat box uses the normal font; empty states inside cards are compact.
- Announcements no longer has an *Activity log* button (it stays under More, `g y` and the activity panel).
- The organization preview shows full old and new paths; new paths are editable.
- Tests: fixed the mock course ending in 1970 and assumptions about paths with spaces, schema version, settings groups and events near midnight.
- CI builds the wheel and sdist, installs each in a clean environment and checks that migrations and web assets are packaged.

### Tracker
- Added course-specific to-dos with optional due dates and web links. They do not change the separate manual Reviewed signal.

### Calendar
- Added daily and weekly recurring events with explicit IANA time zones, DST-aware wall times, a 512-occurrence bound, and separate occurrence/series
  editing and deletion.
- Added local `.ics` import with a review and deduplication by UID, plus recurrence, exception-date and time-zone handling. The calendar export now keeps
  recurring series and their edited or cancelled occurrences.
- Windows installs include the IANA time-zone database needed by `zoneinfo`.

### State and onboarding
- Docker now requires an explicit `APP_DATA_DIR` mount so native and container modes share the canonical native app home instead of silently creating `./data/moodle_app.db`.
- Cross-process advisory locks serialize migrations and file placement; downloads use temporary files and transactional SQLite records.
- Moodle sign-in adds a visible GUI copy action and CLI `--copy`; the CLI rejects a pasted handshake that does not match the current attempt.
- `moodle-tool` is terminal-only and no longer opens or requires a browser GUI or LLM features.
- Rebuild Docker to use these changes: `docker compose up -d --build`.

### AI
- Study now searches note contents locally across all courses or a selected course, with snippets and direct open-result navigation; it does not call a model.
- Documented the existing *Open with default program* workflow and supported file families; verified supported and rejected extensions.
- Study can compile a saved `.tex` file with local `pdflatex`, with shell escape disabled and all generated files kept in a temporary directory.
- Assistant replacements now show a diff, require confirmation, and are rejected if the source changed on disk or in Study since generation.
- Generated notes and study guides can opt into standalone `.tex` output in Settings; Markdown remains the default, and code stubs/audio scripts keep their formats.
- **Slides without readable text.** With `notes.pages.mode` = `auto` (default `off`; *Settings › AI*), PDF pages with no text, little text or garbled
  text are drawn to a picture and described by a new **Slide images** task (`llm.tasks.vision`); the description is inserted at that page before the
  notes are written. OpenAI-compatible vision models and the Anthropic API can see; other providers refuse with a clear error. The confirm always names
  the model and the number of pictures. Descriptions are kept per PDF version in `<data dir>/cache/pages/`. Limits: `notes.pages.max_pages` (30 per file),
  `min_chars`, `dpi`, `max_side`, `max_tokens`.

### Local models
- **No output limit, no thinking, for local OpenAI-compatible servers.** `max_tokens` is no longer sent to a server on this computer (a reasoning model could
  spend the whole budget thinking and return an empty answer; hosted APIs stay capped). The request now also asks the server not to think
  (`chat_template_kwargs: {"enable_thinking": false}`, the field the Qwen3.5 model card gives); a server answering HTTP 400 is asked again without it.
  Per task in `config.json`: `thinking` (true/false), `cap_output` (true/false) and `timeout` (seconds to wait for one answer: 300 for a hosted API, now 3600 for a
  local server; at 300 a slow local model was hung up on, which made LM Studio stop generating, and the request was sent again). A reply that holds only reasoning now fails with a clear message
  instead of "empty answer". LM Studio may ignore the request for Qwen3.5: turn thinking off in the model's settings there.
- **Notes prompts** (`lecture_notes`, `workshop_summary`, version 3): the "files are introduced by `=== File: … ===`" sentence is now conditional, which a
  small model had been reasoning about at length when the text had no such line; the system prompt asks for the finished Markdown only.

### Voice
- **Voice-design engine** (`tts.provider: design`, also *Settings › Voice › Engine*). A second speech engine next to Kokoro, never picked by `auto`: an
  OpenAI-style server whose voice is a text description (`instruct`), e.g. `mlx_audio.server` with `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16`
  running on the Mac itself (MLX needs Apple silicon, so not in Docker; use `http://host.docker.internal:<port>/v1`). Settings: `tts.design_url` (or
  `$TTS_DESIGN_URL`), `tts.design_model`; in `config.json` only: `tts.presets` (name → description), `tts.design_field`, `tts.design_seed`. `tts.voice` is a
  preset (narrator, lecturer, bright) or a description; Kokoro names fall back to the first preset. The audio must match *Audio file* (WAV recommended).
  Untested against a real server: the voice may differ between pieces of a long script.

## 1.0.0 beta 1
Feature complete. Everything below is new or reworked since 0.2.0. A Docker rebuild (`docker compose up -d --build`) picks up the changes; the
Kokoro image is only needed for audio guides.

### AI
- **A model per task.** *Settings › Connections › AI model* is a table: a default, and notes, study guide, audio script, chat and ask each on their own
  provider and model (`llm.tasks.<task>`), with *Test* per row; `llm-check --task` does the same in a terminal. New `cli` provider: any command that takes a
  prompt and prints the answer (`opencode run`, `ollama run`, `llm`), with `{model}`, `{system}`, `{prompt}`; new `local`, `key_env`, `env`, `timeout` options.
- **Every send names its model**, says whether the text stays on this computer or is sent, and to whom. Model endpoints are allowed per page (`LLM_ALLOW`).
- **The AI tab is one *Create* panel**: pick a module and make *Notes*, a *Study guide* or an *Audio guide*. *Ask* became *Chat with the course*; *Library*
  and *Prompts* open from the header. *Rewrite existing* writes a note again (the old text is kept as `.bak`).
- **Notes per week** (one note per week for lectures and workshop summaries) and **per category** (one note per category for the whole term, from the weekly
  notes when up to date, else from the files in parts with a merge); `notes --group term`. The Tracker reads a note's `sources:` list.
- **Audio guides.** A note becomes a spoken script (maths read in words, in the language of *Settings › Voice*) and then an `.mp3`/`.wav` under
  `<module>/Notes/Audio/`, in two steps with a confirm for each. Voice: Kokoro (`docker compose --profile voice up -d`, or in-process with `pip install
  ".[audio]"`). Long scripts are cut by paragraph and cached, so a cancelled run resumes; the time estimate is measured per engine (*Test voice*). In the
  Study quick menu, under *Make*, and playable in the Library. New *Settings › Voice* and a Voice card in Connections.
- **Study quick menu** above the assistant: *Notes for week N*, *<Category>, all weeks*, *Study guide*, *Audio guide*, *+ Module notes*, *Open in AI tab*.
- **Chat: two engines.** *Claude Code* (an agent in a folder you pick; answers stream, tool calls can be opened, conversations continue) and *Model chat* (a
  plain chat over up to 20 files you add, with any provider). Chosen per conversation; default `chat.engine`: Claude Code if found, else Model chat.
- **Claude token** for Docker (*Settings › Connections › AI model*, or `.env`) and *Test Claude Code*, one tiny call that shows the real error.
- Less text: plan usage is one chip in the AI header; card intros are one line; a test keeps UI strings short.

### Docker and setup
- `Dockerfile`, `compose.yaml`, `.env.example`: the app with PDF reading and Claude Code, the study folder mounted, data in `APP_DATA_DIR`, the port on 127.0.0.1
  only, an optional Kokoro service (`--profile voice`).
- **Folder picker** (*Browse…* in Settings and the quick start, *Add folder* in Chat): folder names only, inside your home folder (Docker: `/study`, `/projects`).

### Fixed
- Tracker weeks follow the study folder (a `Week N` folder, then the file name, then Moodle's section); week numbers in names are read in any case.
- A past deadline you ticked done no longer shows as *Overdue*.
- Chat: a local model as the default AI model is no longer passed to `claude --model`.
- Docker: a study folder typed as a path on your computer now explains `/study` and `STUDY_DIR`.
- Folders sort naturally everywhere (`Week 2` before `Week 10`); Study header, tab and *Both* view layout fixes; the collapsed menu keeps its icons in place.

### Known issues
- Not yet tried against real Kokoro and a real container token: the tests use fakes. A small local model may follow the maths-reading rule less well
  than Claude; compare before choosing a default for `audio_script`.
- Three unit tests and two browser tests fail on some setups (`test_plan_covers_all_modules_and_select_limits_what_runs`, `test_badges_digest_tracker_overview`,
  `test_reviewed_flow_over_http_marks_only_downloaded_files`, `test_expand_and_collapse_on_the_moodle_side`) or depend on the date
  (`test_overdue_deadline_ticked_done_leaves_the_list`).

## 0.2.0
- **Files is one view**: Moodle beside your folders with an arrow from every new file to its destination; a folder already divided into weeks takes new files
  into their week; *Download all new* and *Ignore all new* in the header.
- **PDF text extraction is invisible**: once per file version, only when needed, kept in the data folder. Removed: `read`, the *Read* card, *Extract text*.
- **Study replaces Editor**: four sections with tabs, a file creator, and an assistant that reads only what its context list shows.
- **Background jobs**: actions queue, downloads run in parallel, every job can be cancelled, quitting stops at a safe point.
- **Settings has sections**, opening on *Connections*; **Courses** lists every course Moodle has for you and can follow or add one; **year folders** (`Y1/…`).
- Front end, HTTP layer and backend are separate; one set of design tokens. Fixed: icons-only menu overflow, a port already in use, unbounded text cache.

## 0.1.0
First packaged version.
