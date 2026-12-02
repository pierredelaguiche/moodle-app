# Roadmap

## Direction

`moodle-app` is an open-source, local-first application. Native, `serve`, and Docker modes use the same OS-native application-data directory; there is no hosted
product or website in the plan. A GitHub Pages site for static project documentation may be considered later, but it is not a product milestone.

The app should work well with a sensible default and require little setup. Where courses differ, users should be able to tune the behavior without editing JSON
or fighting the automatic organization. Existing files should never be reorganized silently.

## Before 1.0

1.0.0 beta 1 is feature complete (see [CHANGELOG.md](../CHANGELOG.md)). Use it for a term, fix what breaks, and close these validation items before adding
release-critical complexity:

- ~~Validate simultaneous native/container SQLite writes.~~ Done on Colima (virtiofs): locks do not cross the VM boundary and simultaneous writers
  corrupted the database, so a writer lease now stops the second side with a message. Docker Desktop's file sharing was not tested; the lease covers it too.
- Compare a week of real audio scripts from a small local model and Claude before choosing a default for `audio_script`. Open, owner: needs a local
  model and a real course.
- ~~Test Kokoro and Claude Code/token setup on a real installation.~~ Done: *Test Claude Code* works with the signed-in CLI; Kokoro speaks natively and
  from the container. Kokoro needs a VM with more than 2 GB (documented).
- ~~Investigate the setup-dependent test failures listed in the changelog, including the test that depends on the current date.~~ Done: the mock
  course ended in 1970, the "date" test was a real bug (done deadlines stayed *Overdue*), and other failures came from paths with spaces, macOS
  Ctrl-click, events created near midnight and stale assertions. Unit and browser suites pass locally on macOS; the CI matrix has not been run on them.

## Priority 1: Settings and course folder organization

**Status: delivered (Unreleased).** Settings are grouped into Setup, Organization, Sync and files, AI and audio and App (plus Appearance and About),
with search, save/discard drafts and restart indicators. Organization supports every layout below, global and per-course settings, categories,
readable rules, a catch-all, precedence, preview/apply with collisions and Undo, covered by unit tests and a browser test of preview, apply and Undo.
*Automatic* keeps the established category-folder behaviour unless a course already has week folders; layouts inferred from Moodle sections are shown
as a suggestion to accept per course. Since then: presets, cards with *Advanced* parts, every former `config.json`-only option in the page (except
per-task `key_file`, `key_env`, `executable`, `env`), one save bar for the whole page including Organization, and previewable week-name normalization.
Not done (optional): compact or reorderable sections, and export/import of non-secret preferences.

Treat these as one product initiative: settings are where users choose the defaults, while the Files view is where they review and refine the result.

### Settings: simpler to find, safe to tune

Settings are currently split across Connections, Courses, Launch, Folders, Sync, Files, AI, Voice, Models, Appearance, and About. Some advanced options are only
available in the configuration file. Consolidate them into a small number of user goals:

- **Setup:** Moodle connection, study folder, followed courses, and connection status/actions.
- **Organization:** default folder layout, categories, per-course exceptions, and naming.
- **Sync and files:** what to check/download, timing, and file display.
- **AI and audio:** model choices, notes, chat, voice, and usage controls.
- **App:** launch behavior, appearance, and other general preferences.
- Keep infrequently used controls in clearly labeled **Advanced** sections rather than removing configurability.

Add settings search, consistent labels/help, and a clear draft/save/reset pattern. Show which changes take effect immediately and which need a restart. Offer a
guided default setup and optional presets, while keeping individual controls accessible for fine-tuning. Consider a compact layout and reorderable or hideable
optional sections for users who want a shorter settings page. Export/import may be added for non-secret preferences; never include tokens, API keys, or other
credentials.

Use the broad interaction ideas in [Vorssaint Utils](https://github.com/vorssaint/vorssaint-utils) as inspiration: preset-first setup, optional sections,
compact/reorderable settings, and portable preferences. Adapt those ideas to this app; do not copy its implementation.

### Folder organization: automatic first, adjustable per course

Courses do not all have weeks, consistent names, or the same categories. The default must infer a useful layout from Moodle sections, activity/content types,
file names, and the course's existing folders, while allowing a user to correct the inference once and have it remembered.

Offer clear built-in layouts:

1. **Week only:** `<Course>/Week 03/<all files>`.
2. **Week, then content type:** `<Course>/Week 03/Lectures/`, `<Course>/Week 03/Workshops/`, and other configured categories. This matches the common workflow
   where each week's lectures and workshops have separate folders.
3. **Content type, then week:** `<Course>/Lectures/Week 03/` and `<Course>/Workshops/Week 03/`.
4. **Moodle structure:** keep useful section/activity grouping for courses that are not organized by week.
5. **Flat or existing structure:** do not force weeks or categories onto irregular courses.

Organization controls should support:

- A global default and a per-course override. A course can use a different layout, categories, week detection, or naming without changing other courses.
- An automatic mode that learns from a course's existing folders and Moodle structure, explains the suggestion, and handles unknown files conservatively.
- User-editable categories (for example Lectures, Workshops, Coursework, Exams, and Examples), with simple keyword/activity matching and a visible way to resolve
  ambiguous matches.
- A rules editor that can match Moodle section, activity/content type, and filename patterns, then preview the resulting path. Prefer readable rules over
  unrestricted regular expressions.
- A catch-all destination for items the app cannot confidently classify; never silently drop or mislabel them.
- Simple precedence: an explicit per-file destination wins over a per-course rule, which wins over the global layout, which wins over the built-in default.
- A one-click way to accept the suggested layout, and an equally easy way to adjust category names, ordering, and rules later.

For new downloads, apply the selected course layout automatically. Do not move existing files when a setting changes. Instead, offer a per-course preview of
every proposed old-to-new path, flag name collisions and ambiguous classifications, let the user adjust the plan, then apply tracked moves with Undo. Keep file
records, course paths, pending destinations, remembered targets, and generated-note references consistent. Reuse the existing tracked move/subdivide/undo
behavior and extend it rather than creating a second file-moving system.

### Delivery steps and acceptance checks

1. **Agree on the model:** define the layouts, category rules, precedence, fallback behavior, and what the automatic mode may infer. Week-name normalization
   is a previewable part of Organize (done).
2. **Consolidate settings navigation:** group existing controls by user goal, add search and consistent save/reset behavior, and keep advanced controls available.
3. **Add layout presets and per-course overrides:** support the layouts above, categories, and remembered rules. Store defaults in configuration and course-specific
   organization in versioned app data.
4. **Integrate with allocation:** use the same rules for previews, downloads, and later syncs. Preserve explicit per-file choices.
5. **Add preview/apply/undo:** show all affected paths and conflicts before changing existing files.
6. **Test varied course structures:** weekly lecture/workshop courses, courses with no weeks, inconsistent Moodle titles, duplicate filenames, custom folders,
   moved study roots, and recovery through Undo. Verify that downloads and sync continue to use the chosen layout.

## Next features

### Tracker

Per-course to-dos are delivered (Unreleased). The `reviewed` rule is unchanged: review stays manual.

- Add per-course to-dos. The database table already exists, but it is schema-only; implement repository/service, API, and UI support before adding fields.
- Define the meaning of a `reviewed` rule before automating it. Preserve manual review and avoid treating a file opening as proof of study.

### Calendar

Delivered (Unreleased): daily/weekly recurrence with IANA time zones and occurrence/series editing, and `.ics` import with preview and UID
deduplication.

- Add recurring events with explicit timezone and daylight-saving behavior, bounded occurrence expansion, and clear edit/delete behavior for a single occurrence
  versus a whole series.
- Add timetable import with preview and deduplication. Start with `.ics` unless a different real-world input format is needed.

### Study and notes

Delivered (Unreleased): external-editor workflow verified and documented, local notes search, optional `pdflatex` compilation, assistant edits as a
confirmed diff (browser-tested, including rejection when the source changed), opt-in `.tex` notes. Prompt presets already existed (*Tidy*, *Explain*,
*Quiz me*, *Hints*).

- External-editor opening is already present; verify supported file types and make the workflow clear in the UI/docs rather than rebuilding it.
- Add local search across notes, with course filters, useful snippets, and open-result navigation.
- Add optional LaTeX compilation only when a local compiler is available, with clear errors and safe temporary outputs.
- Let the assistant propose edits as a diff. Show the diff and require confirmation; reject applying it if the source changed since it was generated.
- Add selectable prompt presets. LaTeX note output should be opt-in and generated as `.tex`; Markdown remains the default.

### Packaging and connectors

Done: wheel and sdist build and install cleanly in fresh environments (`moodle-app init` creates the current schema), and a CI job now repeats that
check because the other jobs use editable installs. A Windows-path gap (reserved device names such as `CON` or `aux.pdf`) is fixed and tested; no linter
was added because no gap was shown. No connector interface was added: there is no second integration. Release workflow done: a `v*` tag builds
the packages and PyInstaller app folders for macOS (arm64), Windows and Linux into a draft release; the macOS build was tested locally. Open, owner:
create the PyPI project with a trusted publisher (workflow `release.yml`, environment `pypi`), then set `PYPI_PUBLISH=true`; apps are unsigned.

- Verify wheel/source distributions and a clean install; then add pipx/PyPI publishing and decide whether per-OS double-click installers are worth maintaining.
- CI already has a secret scan and cross-platform runs. Add targeted Windows path tests and linting only where they catch gaps not already covered.
- Add a formal connector interface only when implementing a second LMS or calendar sink. Then extract the boundary from the working integration rather than
  designing a speculative abstraction.

## Later

- **Performance:** a synthetic profile (one course, up to 3,000 files) showed linear allocation, about 0.3 s per sync of that course; nothing was
  optimized. Real-course profiling is still open. Profile representative courses and files first; optimize measured bottlenecks before adding caches, parallel calls, or SQLite indexes.
- **Accessibility:** a browser audit (`tests/e2e/test_a11y.py`) and a statement ([ACCESSIBILITY.md](ACCESSIBILITY.md)) exist. Still open: automated
  contrast checks and a screen-reader pass, toward WCAG 2.2 AA.
- **Open-source readiness:** MIT licence, [CONTRIBUTING.md](../CONTRIBUTING.md), [SECURITY.md](../SECURITY.md) (GitHub private reporting; the owner must
  switch it on in the repository settings) and [DATA-FLOW.md](DATA-FLOW.md) are in place. Open, owner: project naming/trademark and university rules for
  automated access. Do not claim certification the software does not have.
- **Project information:** if useful, publish static documentation on GitHub Pages later. This is optional documentation, not a hosted app or a dependency for
  using the software.
