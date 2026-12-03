# Roadmap

`moodle-app` is open source and local first: native, `serve` and Docker use the same app-data folder, with no hosted product. Defaults should work
with little setup, and nothing is reorganized without a preview. Done work is in [CHANGELOG.md](../CHANGELOG.md); this page lists only what is open.

## Before a stable release

- **Default for `audio_script`.** Compare a week of real audio scripts from a small local model and Claude. Needs a local model and a real course.
- **Docker Desktop file sharing.** The writer lease was tested on Colima only; check that it also stops a second writer on Docker Desktop.
- **CI on the current suites.** Unit and browser tests pass on macOS; confirm the full CI matrix (Linux, Windows, Python 3.9 to 3.13) stays green.

## Chat and Agent, and more agent harnesses (planned)

Today *Chat* has two engines: *Model chat* and *Claude Code*. *Claude* means both the model family and the agent, and only one agent is supported.

1. **Two separate options.** *Chat* is a model answering with only the files and messages you add (today's *Model chat*). *Agent* is a harness that
   works inside a project folder with tools (today's *Claude Code* engine). Labels, settings keys (`chat.engine` → `chat.mode` plus `agent.harness`,
   with a migration) and docs stop using "Claude" to mean the agent.
2. **A pluggable harness layer** in its own module, the only code that starts agent processes. One interface: start in a folder, send a message,
   stream events (text, tool call, tool result, done, error), permission mode *ask* / *edit* / *run*, stop and kill the process tree (`host/procs.py`),
   test the connection. Claude Code is the first adapter; each adapter maps its own output and permission flags onto the interface, with a fake
   harness for tests like `tests/fake_claude.py`. Adapters to add, OpenCode first. Each entry gives the licence, how it installs, its output
   format, and how its permission flags map to *ask* / *edit* / *run*. Check every flag against the harness's current docs before building.
   - **Claude Code** (proprietary, Anthropic terms). Install: native installer. Output: `--output-format stream-json`. Permissions: `--permission-mode`
     `default` / `acceptEdits` / `bypassPermissions`.
   - **OpenCode** (MIT). Install: `npm` package or install script. Output: `opencode run` JSON events, or its local server with an event stream.
     Permissions: the `permission` config (`ask` / `allow` / `deny` for edit and bash).
   - **Codex CLI** (Apache-2.0). Install: `npm` or Homebrew. Output: `codex exec --json` (JSONL). Permissions: `--sandbox read-only` /
     `workspace-write`, plus `--ask-for-approval`.
   - **Gemini CLI** (Apache-2.0). Install: `npm`. Output: `--output-format stream-json`. Permissions: `--approval-mode default` / `auto_edit` / `yolo`.
   - **goose** (Apache-2.0). Install: install script or Homebrew. Output: `goose run` with JSON output. Permissions: `GOOSE_MODE` `approve` /
     `smart_approve` / `auto`.
   - **Aider** (Apache-2.0). Install: `pip` (`aider-chat`). Output: plain text only, so it gets no tool events. Permissions: confirm prompts for
     *ask*, edits to added files for *edit*, `--yes-always` for *run*; auto-commits off.
3. **Docker.** Harnesses are optional installs (build args like `INSTALL_CLAUDE`) or compose profiles, never baked into the main image.
4. **Security as today.** Project folders stay inside the study folder or added folders. A confirm names the model and says where the text goes. No
   keys in config or the image. Each adapter starts in the confirmed folder only, and *run* needs the same explicit choice as now.

## Settings

- Compact or reorderable sections for a shorter Settings page.
- Export and import of non-secret preferences; never tokens or keys.

## Front end

- **Move the whole front end to Preact, one page at a time.** One way to write pages instead of two, one store instead of `Jobs.watchers`,
  `App.listeners` and hand redraws. Order:
  1. Chat (streams into a growing thread, like the Study thread did) and Activity (redraws the job list on every poll). Measure before and after,
     as for Files and Study.
  2. The AI page, Settings and the Study assistant panel (large forms, drafts and chips kept in sync by hand).
  3. The simple pages (Dashboard, Deadlines, Announcements, Tracker, Calendar, Help) when they are next changed; they gain consistency, not speed.
  4. Shared helpers last: wrap or rewrite `Selectable`, dialogs, the context menu, the palette and the selection bar as components, then remove
     `Jobs.watchers`, `App.listeners`, `h()` and `icon()` once nothing uses them.

  The editor textarea, KaTeX, arrow measuring, drag and drop and band selection stay imperative, mounted through refs. Browser tests must pass after
  each page. See *Front end: Preact islands* in [ARCHITECTURE.md](ARCHITECTURE.md).

## Packaging

- **PyPI.** Owner: create the PyPI project with a trusted publisher (`release.yml`, environment `pypi`), then set `PYPI_PUBLISH=true`.
- **Signed apps.** The release apps are unsigned; decide whether signing and per-OS installers are worth maintaining.
- **Connector interface.** Only when a second LMS or calendar sink is built: extract the boundary from the Moodle integration, not before.

## Quality

- **Performance.** Profile real courses (the synthetic 3,000-file profile was linear) before adding caches, parallel calls or indexes.
- **Accessibility.** Toward WCAG 2.2 AA: automated contrast checks and a screen-reader pass ([ACCESSIBILITY.md](ACCESSIBILITY.md)).

## Project

- **Owner decisions.** Turn on private vulnerability reporting on GitHub, settle the project name and trademark, and check university rules on
  automated access. Claim no certification the software does not have.
- **Docs site.** Optionally, static documentation on GitHub Pages. This would be docs only, not a hosted app.
