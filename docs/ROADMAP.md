# Roadmap

Planned work only. What each release shipped is in [CHANGELOG.md](../CHANGELOG.md). The app stays open source and local first: native, `serve`
and Docker share one app-data folder, there is no hosted product, defaults work with little setup, and nothing is reorganized without a preview.

## Before 2.0.0 stable

- **Default model for `audio_script`.** Compare a week of real audio scripts from a small local model and Claude, then pick the default.
- **Docker Desktop.** Check that the writer lease stops a second writer on Docker Desktop, not only on Colima.
- **Mac app: finish sign-in from the browser.** *Use my browser instead* cannot get the key back (the `moodlemobile://` address is hidden
  by browsers). Options: register `moodlemobile://` in the Mac app so the browser hands the address over (check the Moodle app on the same Mac
  does not take it), or a page that shows the address to copy.
- **Organize with a real model.** Try *Ask* with a local model and Claude on a messy real course and tune its prompt.

## Desktop app (Tauri), with one-step Moodle sign-in

Goal: install like any app and sign in to Moodle in under a minute, with no terminal, no inspector and no pasted token.

Status: steps 1 and 2 are built (`desktop/`) and work against the mock Moodle; releases build an unsigned Apple silicon `.dmg`, the project page
links to it, and *Settings › Add-ons* installs Claude Code and the Kokoro voice. The sign-in window works with a real Lancaster login (December 2026). Not built: the `studyhall://` fallback. Step 3 still needs the timed run
on a fresh Mac account.

1. **Prototype on macOS.**
   - A Tauri 2 shell (`desktop/`, Rust) runs the Python app as a sidecar: the PyInstaller folder `release.yml` already builds, started with
     `serve --open none` on a free port (needs a way for `serve` to report its address and token on one machine-readable line). The shell reads them and loads the existing UI in its window.
     The UI is unchanged; the server's localhost, token and Host rules stay as they are.
   - Quitting the window stops the sidecar (and its process tree, `host/procs.py`); a second launch focuses the open window.
2. **Sign-in that catches the token.**
   - *Sign in to Moodle* opens `admin/tool/mobile/launch.php` in a second Tauri window. Students use their university login as usual.
   - The window's navigation hook sees the `moodlemobile://token=…` redirect, closes itself and hands the string to `/api/setup/token`,
     which already checks the passport and saves the token. The browser flow with pasting stays for `serve` and Docker.
   - Lancaster reports `typeoflogin` 2 (browser sign-in). If an embedded window is refused by a university login, fall back to the system
     browser plus a `studyhall://` link back into the app (Tauri deep-link plugin); never register `moodlemobile://`, which the official app owns.
3. **Measure before going further:** time from first launch to first file list, on a fresh Mac account with a real Lancaster login. Target under 3
   minutes, sign-in under 1.
4. **Then:**
   - Signing and notarization (Apple Developer account, owner decision); without them macOS warns on first open.
   - Builds for Apple Silicon and Intel (a universal `.dmg`).
   - **Windows:** an `.msi`/NSIS installer from a `windows-latest` job in `release.yml` (WebView2, already on Windows 10/11). The shell needs
     a Windows way to stop the server's process tree (`taskkill /T`, as `host/procs.py` does; the stdin-EOF stop already works there). Unsigned
     builds show a SmartScreen warning until there is a code-signing certificate. Add-ons: Claude Code and uv have PowerShell installers.
   - **Linux:** an AppImage and a `.deb` from an `ubuntu-latest` job (WebKitGTK). The sign-in window's `moodlemobile://` catch must be checked on
     WebKitGTK; the Terminal sign-in for Claude Code becomes "run `claude` in a terminal".
   - Each platform gets the same smoke test as the macOS job (start the sidecar, `init`), and the project page offers the right download per system.
   - Updates through the Tauri updater against GitHub releases.
   - Desktop extras: a menu bar icon that checks Moodle in the background, notifications for new files and deadlines, start at login, the native
     folder picker and *Show in Finder*, and the Moodle token in the Keychain.
   - The data folder stays the same as `serve` and Docker, so all three keep working on one database.

Risks: Rust and Tauri in CI; app size (sidecar about 40 MB); the sidecar and the window must agree on one port and token; university login pages that
block embedded windows (handled by the system-browser fallback).

## More universities and other learning systems

Today the app is Lancaster-first: `moodle/sites.json` lists one university (Lancaster) and marks it `default`, so its address is the example in the
setup field, and *Lancaster University* (never the bare word *lancaster*, which is also a city) or the student portal
resolve to its Moodle; messages name it as *Lancaster University (United Kingdom)*. Everything else already works for any Moodle. To support more:

1. **Known universities.** Add entries to `sites.json` (or load it from the project page so new ones need no release). Replace the single `default`
   with a picker: type the university's name, pick from matches shown with full name, country and address (never a bare town name), fall back to an
   address. Drop `default` once the picker exists.
2. **A connector layer.** `moodle/` becomes one connector behind an interface: sign in, list courses, list files and deadlines, download. Each
   `sites.json` entry's `lms` picks the connector (`moodle` now; `managebac`, `canvas`, `blackboard` later). Sync, Files, Deadlines and the database
   talk to the interface, not to Moodle. Moodle-only words in the UI (*Check Moodle*, *Moodle pane*) become the connector's name.
3. **Sign-in per connector.** Moodle uses the mobile-app token; others use their own API keys or OAuth. The desktop app's sign-in window
   (above) takes a per-connector start address and a rule for spotting the success redirect.
4. **Data.** Records gain a source (site id) so one study folder can hold courses from two systems (for example a school on ManageBac and a
   university on Moodle). Schema change with a migration.
5. **What changes for Lancaster:** nothing visible; its entry stays, without `default`.

Do 1 when a second university asks; do 2 to 4 together, only when a second system is actually built.

## Chat and Agent, with more agent harnesses

1. **Two separate options.** *Chat*: a model answering with only the files and messages you add. *Agent*: a harness working inside a project
   folder with tools. Settings keys move from `chat.engine` to `chat.mode` plus `agent.harness`, with a migration; labels and docs stop using
   "Claude" to mean the agent.
2. **A pluggable harness layer** in its own module, the only code that starts agent processes. One interface: start in a folder, send a message,
   stream events (text, tool call, tool result, done, error), permission mode *ask* / *edit* / *run*, stop and kill the process tree (`host/procs.py`),
   test the connection. Each adapter maps its output and permission flags onto it, with a fake harness for tests. Check every flag against the
   harness's current docs before building. Adapters, OpenCode first after Claude Code:
   - **Claude Code** (proprietary, Anthropic terms). Native installer. `--output-format stream-json`. `--permission-mode` `default` /
     `acceptEdits` / `bypassPermissions`.
   - **OpenCode** (MIT). `npm` or install script. `opencode run` JSON events, or its local server's event stream. `permission` config
     (`ask` / `allow` / `deny` for edit and bash).
   - **Codex CLI** (Apache-2.0). `npm` or Homebrew. `codex exec --json` (JSONL). `--sandbox read-only` / `workspace-write`, plus `--ask-for-approval`.
   - **Gemini CLI** (Apache-2.0). `npm`. `--output-format stream-json`. `--approval-mode default` / `auto_edit` / `yolo`.
   - **goose** (Apache-2.0). Install script or Homebrew. `goose run` with JSON output. `GOOSE_MODE` `approve` / `smart_approve` / `auto`.
   - **Aider** (Apache-2.0). `pip` (`aider-chat`). Plain text only, so no tool events. Confirm prompts for *ask*, edits to added files for
     *edit*, `--yes-always` for *run*; auto-commits off.
3. **Docker.** Harnesses are optional installs (build args like `INSTALL_CLAUDE`) or compose profiles, never in the main image.
4. **Security.** Project folders stay inside the study folder or added folders; a confirm names the model and where the text goes; no keys in
   config or the image; each adapter starts only in the confirmed folder, and *run* needs an explicit choice.

## LearnHarness: learn from the downloaded files

[LearnHarness](https://github.com/amosblomqvist/learnharness) (AGPL-3.0, Electron) is a local AI tutor: it measures what you know, plans and
teaches a lesson, sets practice, and keeps a knowledge graph. It reads attached files from their path and imports `.md` and `.pdf` into its
graph. Studyhall already has the course files, deadlines and AI notes, so the two fit: Studyhall fetches and files, LearnHarness teaches.
Studyhall links to it and never imports its code (different licences).

1. **Hand off files.** *Learn in LearnHarness* on a file, a week or a module in Files and Study: copies their paths (and a short goal such as
   "Week 5 of Statistics, exam on 12 Jan") for its paperclip, and opens the app if it is installed. No deep link was found in December 2026;
   use one if it gets added.
2. **Export for the graph.** Write a module's AI notes and transcripts as Markdown into a folder LearnHarness can import with
   *Extract files → Folder*, one subfolder per week. Its import sends the text to the user's own model; the confirm says so.
3. **A LearnHarness plugin** (in its own repository, against its plugin API v1): reads Studyhall's local API (token, Host rule) to list
   modules, weeks and upcoming deadlines, attaches files, and suggests practice before a deadline. Plugins there are trusted local code, so it
   stays read-only and never sees Moodle tokens.
4. **Settings › Add-ons** shows whether LearnHarness is installed, with a link to its download page.

## Front end: the remaining pages on Preact

One way to write pages and one store, replacing `Jobs.watchers`, `App.listeners` and hand redraws. Order:

1. Chat (a streaming thread). Measure before and after.
2. The AI page, Settings and the Study assistant panel.
3. Dashboard, Deadlines, Announcements, Tracker, Calendar and Help, each when it is next changed.
4. Shared helpers: `Selectable`, dialogs, the context menu, the palette and the selection bar as components; then remove `Jobs.watchers`,
   `App.listeners`, `h()` and `icon()`.

The editor textarea, KaTeX, arrow measuring, drag and drop and band selection stay imperative, mounted through refs. See *Front end: Preact
islands* in [ARCHITECTURE.md](ARCHITECTURE.md).

## Files and Organize

- **Undo history.** Undo past organizes and moves, not only the last one.

## Settings

- Export and import of non-secret preferences; never tokens or keys.

## Packaging

- **PyPI.** Owner: create the PyPI project with a trusted publisher (`release.yml`, environment `pypi`), then set `PYPI_PUBLISH=true`.
- **Signed apps.** Decide whether code signing and per-OS installers are worth maintaining.

## Performance and scale

Sized for real students, not stress tests: a year is 6–8 modules, a whole degree about 30, each with 100–300 files.

1. **Realistic test data.** `tests/mock_moodle.py` generates two sizes from real course shapes (weeks, sections, PDFs, slides, a few large
   videos): *one year* (8 modules, ~1,500 files, 150 announcements, 60 deadlines) and *a degree* (30 modules over 4 years, ~5,000 files,
   with past years already downloaded into a temp study folder).
2. **A few timed checks** (`tests/perf/`, run on demand and weekly in CI, not on every push), each with a budget on an ordinary laptop:
   - Moodle check with nothing new: under 10 s for one year.
   - `/api/tree` and opening Files: under 300 ms for the degree.
   - Organize preview of one module and the command palette search: under 1 s and 100 ms.
   - Desktop app start to first window: under 3 s.
3. **Fix only what fails a budget,** smallest change first: an SQLite index, skipping unchanged courses, caching the tree between checks,
   drawing only visible rows in long lists. Larger rework only if profiling shows those cannot reach the budget.

## Quality

- **Accessibility.** Toward WCAG 2.2 AA: automated contrast checks and a screen-reader pass ([ACCESSIBILITY.md](ACCESSIBILITY.md)).

## Project

- **Owner decisions.** Turn on private vulnerability reporting on GitHub, check the new name for trademark conflicts, and check university rules on
  automated access. Claim no certification the software does not have.
- **Docs site.** Optional static documentation on GitHub Pages; docs only, not a hosted app.
