# Roadmap

Planned work only. What each release shipped is in [CHANGELOG.md](../CHANGELOG.md). The app stays open source and local first: native, `serve`
and Docker share one app-data folder, there is no hosted product, defaults work with little setup, and nothing is reorganized without a preview.

## Before 1.1.0 stable

- **Default model for `audio_script`.** Compare a week of real audio scripts from a small local model and Claude, then pick the default.
- **Docker Desktop.** Check that the writer lease stops a second writer on Docker Desktop, not only on Colima.
- **Organize with a real model.** Try *Ask* with a local model and Claude on a messy real course and tune its prompt.
- **New project name.** Rename the package, CLI, Docker service, app-data folder (with a migration) and docs.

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
- **Connector interface.** Only when a second LMS or calendar sink is built: extract the boundary from the Moodle integration.

## Quality

- **Performance.** Profile real courses before adding caches, parallel calls or indexes.
- **Accessibility.** Toward WCAG 2.2 AA: automated contrast checks and a screen-reader pass ([ACCESSIBILITY.md](ACCESSIBILITY.md)).

## Project

- **Owner decisions.** Turn on private vulnerability reporting on GitHub, check the new name for trademark conflicts, and check university rules on
  automated access. Claim no certification the software does not have.
- **Docs site.** Optional static documentation on GitHub Pages; docs only, not a hosted app.
