# User guide

**Help** (bottom left of the app) has the quick start and the keyboard and mouse reference. This page is the longer version.

## Files
Only files you tick are downloaded; the rest stay listed as *New*. Files land in `<module>/<Category>/<file>` (Lectures, Workshops, Coursework, …; the
keywords are configurable), in `Week NN/` sub-folders once three or more files of a week arrive. A folder already divided into weeks takes every new file
straight into its week (a missing one is created, named like its siblings). A copy you already have in the module is not downloaded again; files you move
are followed; updated files keep the old copy in `_old_versions/`.

**Which week?** A week in the file or activity name (`Week 3`, `w03Lab`) wins over Moodle's section, since lecturers often upload into the wrong one;
then a leading lecture number (`03_…`), the section name, the section number. Once a file sits in a `Week N` folder, that folder decides, also for the
Tracker and notes. `moodle-app audit` lists files whose folder disagrees.

**Arrows.** Each file still on Moodle has an arrow to the folder it will be saved in (dashed: suggested; solid: your choice; one colour per destination).
Download follows the arrow. Drag a Moodle file onto a folder to download it there; *Change destination…* only moves the arrow; *Arrows* shows every new
file or the selection only. Right-click for new folder, split by week, create notes, rename, move, delete (one file, to the trash). `p` previews without
saving. Folders sort naturally (`Week 2` before `Week 10`).

**Selecting.** Click a row or its round box; Shift selects a range, Ctrl/Cmd toggles one, dragging over empty space selects what it touches, Ctrl/Cmd+A
selects all, Esc clears; long-press on touch screens. The bottom bar and the right-click menu offer the same actions; undoable ones offer *Undo*.

**Background work.** Checking Moodle, downloads and AI jobs run in the background. The line under *Check Moodle* shows what runs; click it to cancel or
read a log. Jobs queue (yours before a waiting check), downloads fetch several files at once (*Settings › Sync*), and cancelling or quitting stops at the
next safe point: saved files stay, partial ones are removed.

**Keys.** `Ctrl/Cmd K` jump anywhere · `g` then `h f i t c d a y k s` go to Dashboard, Files, AI, Tracker, Calendar, Deadlines, Announcements, Activity
log, Chat, Settings · `Shift R` check Moodle · `[` collapse the menu · `?` help. Files: `d` download, `i` ignore, `u` un-ignore, `p` quick look, `F2`
rename, `m` move, `n` new folder, `g` create notes, `r` mark reviewed. Study: `Ctrl/Cmd S` save, `Ctrl/Cmd Enter` send to the assistant.

## Deadlines and the calendar
A sync reads assignments (due, cut-off, your submission and grade status, extensions), quiz close times and calendar events, and logs moved dates. Tick or
hide each deadline; your ticks survive syncs. The Calendar page has a feed link on the running app. Apple Calendar subscriptions kept in iCloud are fetched
by Apple's servers, which cannot reach `localhost`: subscribe under *On My Mac*, or import `moodle-app ics --out deadlines.ics` (re-importing updates events).

## Study
Pick a module. The work area has four sections (two rows of two), each a stack of tabs; empty sections take no room. Click opens a file in the current
section; drag a file or tab onto another section (or Alt-click / ⧉ for one of its own). Drag the bars to resize (double-click resets). Markdown opens
typeset, with *Edit* and *Both*. *New file* creates a note or text file in the module.

The **quick menu** above the assistant fits what is open: *Notes for week 3*, *Lectures, all weeks*, *Study guide*, *Audio guide for this note* and *+ Module
notes* (every note of the module as context, cut to fit). Each of the first four shows the plan, the model and where the text goes, then opens what it wrote.
The **assistant** answers only about what its context list shows: open files (with unsaved edits), files you add, a selection or pasted text. Answers can be
copied, inserted, used to replace the text (not saved until you press Save) or saved as a note. Its header names the model and where the text goes.

Editing is careful: a save is refused if the file changed on disk after you opened it; the previous version is copied to `<data dir>/backups/` (last 10 per
file); writes are atomic; only UTF-8 text up to 2 MB opens; symbolic links are never followed. Notes you edited are left alone from then on.

## AI
Model requests are accepted only from the **AI** page, the **Study** assistant and the **Chat** page, and nothing is sent until you press Create, Send or
Ask. PDFs are turned into text once per version, only when needed, and kept in `<data dir>/cache/text/` (pruned after 120 days), never in your folder.

- **Create › Notes** (per module or all): always through an editable plan with a token estimate. *Per week*: one note per week for lectures and workshop
  summaries (`Notes/Lectures/Week 03.md`); *per category (whole term)*: one note per category (`Notes/Lectures/Lectures - all weeks.md`), from the weekly
  notes when they are up to date, else from the files in parts with a merge. Code stubs and coursework notes stay one per file; deadlines found in
  coursework notes go to the Calendar once each. *Rewrite existing* writes a note again (the old text is kept as `.bak`).
- **Slides without readable text** (*Settings › AI*, `notes.pages.mode`, off by default): with *Describe them from a page image*, pages that have no text,
  very little, or garbled text (diagrams, scans, broken fonts) are drawn to a picture and described by the **Slide images** model; the description is
  inserted at that page, so the notes cite it as (p.N). Needs `[pdf]` and a model that can see: an OpenAI-compatible vision model (LM Studio, Ollama,
  vLLM) or the Anthropic API. The confirm always names that model and the number of pictures. Each page is described once (kept in
  `<data dir>/cache/pages/`; delete it to describe again). Up to `notes.pages.max_pages` (30) pages per file.
- **Create › Study guide**: a study guide for a module (task `guide`), from its notes and files.
- **Create › Audio guide**: two visible steps. First a spoken script of a note or guide (task `audio_script`; maths read in words; in the language of
  *Settings › Voice*), saved as `<module>/Notes/Audio/<name> - script.md` (edit it before it is spoken). Then speech, saved as `.mp3` or `.wav` beside it.
  Long scripts are cut into pieces and cached, so a cancelled run resumes. The time shown beforehand is measured per engine (*Test voice* updates it).
  Voice: Kokoro (container, or in-process with `pip install ".[audio]"`); voice, speed, language and length are in *Settings › Voice*.
- **Chat with the course**: the Study assistant on the AI page. **Library** lists what was generated, plays audio and removes calendar deadlines.
  **Prompts** can be edited (kept in `<data dir>/prompts/`; *Reset* restores the built-in).
- Usage: with the signed-in `claude` command, the 5-hour and 7-day windows are one chip in the AI header; runs stop at `llm.stop_at` (default 80%).

### Models: any provider, one per task
*Settings › Connections › AI model* is a table: a default, and a row per task (notes, study guide, audio script, chat, ask, slide images) that uses the default until you
choose otherwise; each row has *Test* (one tiny call, no course text). The same in `config.json`:

    "llm": {"provider": "auto", "model": "haiku",
            "tasks": {"guide": {"model": "sonnet"},
                      "audio_script": {"provider": "openai_compat", "base_url": "http://localhost:11434/v1", "model": "qwen3:14b"},
                      "chat": {"provider": "cli", "command": ["opencode", "run", "{prompt}"]}}}

| Provider | Uses | Options |
|---|---|---|
| `auto` (default) | an Anthropic API key if there is one, else the signed-in `claude` command | `model`, `stop_at` |
| `claude_cli` | the signed-in `claude` command (your plan, with its limits) | `model`, `executable`, `stop_at` |
| `claude` | the Anthropic API with a key | `model`, `key_file`, `key_env`, `base_url` |
| `openai_compat` | any OpenAI-style server: Ollama, LM Studio, llama.cpp, vLLM, hosted APIs | `base_url`, `model`, `key_env` or `key_file`, `local` |
| `cli` | any command that takes a prompt and prints the answer | `command`, `model`, `local`, `env`, `timeout` |

- **`cli` command**: a list of arguments (one line in Settings). `{model}`, `{system}` and `{prompt}` are replaced inside any argument; without `{prompt}`
  the prompt goes to stdin, without `{system}` the instructions precede the prompt. No shell runs it, and it starts in an empty temporary folder. Examples:
  `["ollama", "run", "{model}"]`, `["llm", "-m", "{model}", "-s", "{system}"]`.
- **Where the text goes**: every confirm says "stays on this computer" or "sent to …". A `localhost` server counts as local; set `"local": true` when the
  address cannot tell (a container name) or a command answers on this computer. Without it a command counts as sending.
- **Keys** never go in `config.json`: `key_env` names an environment variable, `key_file` a file in the data folder, or add a key in Settings.
- A task entry that names a provider uses only its own keys; one without a provider changes just those keys of the default.

## Chat
Two engines, chosen per conversation (*Engine* above *New chat*; default *Settings › AI › Chat engine*: Claude Code when found, else Model chat).

**Claude Code**: pick a project (a module folder, the study folder, or a folder you add; not your home folder or the disk root). Each message runs the
`claude` command in that folder; the answer streams and every file it read is a line you can open. Conversations continue and are saved in
`<data dir>/chat/`. Per conversation choose the model (Claude models only) and what Claude may do: *Read files* (default), *Read and edit files*, or *Edit
files and run commands* (no confirmation: use it on a folder you have a copy of). Stop keeps what arrived.

**Model chat**: *Add context…* picks up to 20 files (PDF or text) of a module or the study folder; only those and your messages go to the model (task
`chat`, any provider), after a confirm once per model. Nothing runs on your computer and it cannot edit files. If the chat model is a Claude one, the page
suggests Claude Code.

## Settings
**Connections** shows each connector with its state and actions: Moodle, the study folder, the AI model (per-task table, API key, Claude token, *Test Claude
Code*), the voice (*Test voice*) and the calendar feed. **Courses** lists every course Moodle has for you: a course is followed when a folder starts with its
module code; others (earlier years, no code) can be followed from the list, and a course you are not enrolled in can be added by its address
(`…/course/view.php?id=123`) if Moodle lets you open it. Module folders may sit in year folders (`Y1`, `Year 2`); a followed course is offered a folder in its
year (the level digit of its code, else its start date), and *Follow all* does this for every course. Moving the study folder up or down a level keeps records.
The option sections (Launch, Folders, Sync, Files, AI, Voice) check values and keep other keys untouched; fields marked *restart* apply at the next start.
*Browse…* lists folders to click through (in Docker: `/study` and `/projects`). Course keywords and rare model options (`env`, `timeout`, `key_env`)
are edited in `config.json`.

## Commands
| Command | What it does |
|---|---|
| `serve [--port N] [--open tab\|window\|none]` | the web interface |
| `init`, `token`, `courses`, `status` | terminal setup and inspection |
| `sync [--only files,deadlines,announcements] [--course X] [--if-due]` | ask Moodle what changed and record it |
| `pending`, `download --all` | list / download new files |
| `deadlines [--all]`, `announcements [--unread --full]`, `history`, `digest` | read what the last sync found |
| `ics [--out FILE]` | deadlines as an iCalendar file (stable UIDs) |
| `audit [--fix]` | files in the wrong week or category folder |
| `llm-check [--task T]` | test the model connection, the default or a task's |
| `notes MODULE [--what lectures,summaries,code,coursework,guide,all] [--group week\|term] [--week N] [--dry-run] [--yes] [--force]` | study material from the terminal, with the same confirm guard |
| `probe` | read-only check of what your token can do (`probe_report.json`, field names only) |
