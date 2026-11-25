# Roadmap

1.0.0 beta 1 is feature complete (see [CHANGELOG.md](../CHANGELOG.md)). Before 1.0: use it for a term, fix what breaks, and settle the open points.

## Open points
- A small local model may follow the maths-reading rule of audio scripts less well than Claude. Compare one week of real notes before choosing a default for
  `audio_script`.
- Try Kokoro and a container token for real (`docker compose --profile voice up -d`; *Test voice*, *Test Claude Code*).
- The tests that fail on some setups (listed in the changelog) need a look; one depends on today's date.

## Ideas, roughly in order
0. **Normalise names across Y1-Y3**: one style for week folders, file names and categories, chosen in Settings, shown as a plan (old → new per module) and applied as
   tracked moves with Undo. `weeks.week_name` and `Layout.subdivide` are the building blocks.
1. Tracker: per-course to-dos, a `reviewed` rule beyond manual ticks.
2. Calendar: recurring events, timetable import.
3. Files: remembered allocation rules by pattern, touch drag and drop.
4. Study: open in an external editor, LaTeX compile, search across notes, the assistant proposing edits as a diff.
5. Notes: LaTeX output, more prompt presets.
6. Packaging: pipx/PyPI, a double-click build per OS, Windows path tests, lint and a secret scan in CI.
7. Connectors as formal interfaces once a second one exists: another LMS behind `moodle/fetch.py`, a CalDAV/Outlook calendar sink.

## Later, bigger
- **Faster backend**: profile first (likely network, PDF text and model calls); cache the folder tree, parallel Moodle calls, SQLite indexes.
- **Accessibility**: WCAG 2.2 AA (keyboard trees, focus, contrast, reduced motion), axe in the browser tests, an accessibility statement.
- **Going public**: rename (*Moodle* is a trademark), check the university's rules on automated access, and give universities a security overview and a data-flow statement
  (software is not "ISO-certified"). If hosted: privacy notice, Impressum, terms, a "not affiliated" note.
- **Website, data local**: host the front end (no build step) and keep the app on your machine; a browser-only version is blocked by Moodle's CORS, folder access
  (Chromium only) and the local `claude` command.
