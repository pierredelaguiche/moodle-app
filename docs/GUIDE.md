# User guide

**Help** (bottom left of the app) has the quick start and the keyboard and mouse reference. This page is the longer version.

## Getting started
Which version to install is in the [README](../README.md#which-one-should-i-use). These steps are the same in all of them; the pictures are the Mac app.

**1. Open the app.** The Mac app opens in its own window; the other versions open in your browser. The first time, it shows *Help › Quick start*.
On a Mac, the first open of a downloaded app is blocked once because it is not signed: right-click Studyhall in Applications, choose *Open*,
then *Open* again.

**2. Choose your university and study folder.** Start typing your university's name and pick it from the list (or paste any page of your
Moodle). For the study folder, press *Browse…* and pick the folder that holds, or will hold, one folder per module. Press *Save*.

![Step 1: university and study folder](img/start-1-university.png)

**3. Sign in to Moodle.** Press *Sign in to Moodle*. In the Mac app a window opens with your university's usual login page; log in and it closes
by itself. In a browser, a Moodle tab opens instead: after logging in, copy the address it tries to open (it starts `moodlemobile://token=`) and
paste it under *In a browser: paste the address Moodle sends you to*. Either way the app gets a read-only token, never your password.

![Step 2: signed in](img/start-2-signed-in.png)

**4. Check Moodle and pick files.** Press *Check Moodle* (bottom left). Files then shows your Moodle courses on the left and your folders on the
right, with an arrow from each new file to the folder it will go to. Tick the files you want and press *Download*, or *Download all new*.

![Step 3: Files after the first check](img/start-3-files.png)

**5. Optional: Add-ons.** *Settings › Add-ons* installs Claude Code (AI notes and chat with your Claude plan) and the Kokoro voice (audio
guides), and finds Ollama or LM Studio if you have them. Each shows its size and can be removed.

![Settings › Add-ons](img/start-4-addons.png)

If Moodle later signs you out (a password change, an expired sign-in), the sidebar says *Moodle signed you out*: press *Sign in again*.

## If you get stuck
**Which Mac do I have?** Apple menu › *About This Mac*. If *Chip* says Apple M1, M2, M3 or newer, use the Mac app. If it says *Processor* and
Intel, use the version from the code (see the README).

**macOS will not open the app.** It is not signed by Apple yet, so macOS blocks it the first time. Try to open it once, then go to *System
Settings › Privacy & Security*, scroll down and press *Open Anyway* next to Studyhall. On older macOS (14 and earlier), right-click the app,
choose *Open*, then *Open* again. You only do this once.

**My university is not in the list.** Open your Moodle in your browser, copy the address from the address bar (any page works), and paste it
instead. The app finds the right address and tells you if it is not Moodle.

**The study folder is "not found".** The folder must already exist. Make one first (for example *University* in *Documents*), then choose it with
*Browse…*. Put your existing module folders inside it if you have them: files you already have are recognised and not downloaded again.

**Signing in, in a browser (Windows, Linux, the code version).** After you log in, Moodle tries to open an address starting `moodlemobile://`.
Your browser cannot open it; that is expected. Copy that address and paste it in the app. If you cannot find it, use *I cannot find that
address* in the app for the step-by-step way. The Mac app does this for you.

**Does it change anything on Moodle?** No. It only reads, like the Moodle phone app. It never submits, posts or marks anything.

**Does AI cost money?** The app itself is free. AI notes need either a Claude plan (Pro or higher) with Claude Code signed in, or an Anthropic
API key, which is billed per use; or a free model on your computer (Ollama, LM Studio), which is slower and needs a recent computer. Check your
university's rules before sending course material to an online model. The Kokoro voice is free and runs on your computer.

**Where are my files and settings?** Your downloaded files are in your study folder. The app's database and settings are in
`~/Library/Application Support/studyhall` (Mac), `%APPDATA%\studyhall` (Windows) or `~/.local/share/studyhall` (Linux). *Settings › App* shows
the exact place. Deleting the app never deletes either.

**How do I update?** Download the new version from the [latest release](https://github.com/pierredelaguiche/studyhall/releases/latest) and replace
the old app (on a Mac, drag it to Applications and choose *Replace*). Your files, settings and sign-in stay.

**How do I remove it?** Remove add-ons first in *Settings › Add-ons* if you installed any, then delete the app. To remove your data as well, delete
the data folder named above. Your study folder is yours and is never touched.

**Still stuck?** In the app, *Help › If something goes wrong*. Or [report the problem](https://github.com/pierredelaguiche/studyhall/issues) with
what you pressed and what the app said.

## Desktop app (macOS)
`Studyhall.app` (the `.dmg` on the releases page, or built from `desktop/`) is the same app in its own window. Quitting the window stops it; opening
it again while it runs brings the window back. *Sign in to Moodle* opens a sign-in window: log in as usual and the app connects by itself, with
nothing to copy. Links to other sites open in your browser.

**Signed out.** When Moodle stops accepting the saved sign-in (it expired or you changed your password), the sidebar says *Moodle signed you out*:
press *Sign in again*. In a browser the same button opens the Moodle page and the quick start's paste box.

**Add-ons** (*Settings › Add-ons*) install optional parts and show their size; each install runs as a job you can watch or cancel.
- *Claude Code*: Anthropic's official installer. Then *Sign in…* opens Terminal with `claude` (sign in there once) and *Test* checks it.
- *Kokoro voice*: about 1.2 GB (Python 3.12, Kokoro, the voice model) in the add-ons folder of the data folder. It runs only while audio is made or
  you press *Start*, and stops when the app quits. *Remove…* deletes it; audio guides you made stay. A voice server address set in Settings wins.
- *Ollama*, *LM Studio*: found when they run; *Use* plus a model name makes one the default AI model (text stays on this computer). Otherwise a link to get them.
The installers and package lists are config keys under `addons` in config.json.

## Files
Only files you tick are downloaded; the rest stay listed as *New*. *Show* lists one state at a time (New, Updated, Ignored, Deleted here,
Downloaded, Everything; New by default), and module headings count new, updated and deleted files, never ignored ones. Drag the line between the two
panes to resize them (arrow keys too; double-click resets; remembered). *Expand* opens one more level and *Collapse* closes the deepest open one; the first time, each side opens as many levels as fit without scrolling, and after that the open folders are remembered. *Settings › Organization* chooses the default layout. Automatic follows a course's existing
week folders; otherwise it keeps category folders (week subfolders once `week_folders.threshold` files share a week) and shows a suggestion from the
Moodle sections that you can accept for that course. *Keep existing structure* follows existing week folders and otherwise saves
new files flat in the module. Choose Week only, Week then content type, Content type then week, Moodle structure, Flat or
Keep existing structure; configure category names, keywords, readable matching rules, catch-all folder and week naming there. Unknown matches go to the
catch-all rather than being guessed. A course can override the global layout and rules. Explicit per-file destinations take precedence. Changing a setting
never moves existing files. *Folder name style* and *File name style* (Title Case, snake_case, Snake_Title, kebab-case, PascalCase, camelCase…) apply to
new downloads; an existing folder whose name differs only in style is reused. A copy already in the module is not downloaded again; files you move are followed; updated files keep the old copy in `_old_versions/`.

**Organize.** *Download* and *Organize* at the top of Files switch modes. Organize slides your folders to the left and puts the plan on the right, with
the same panes, splitter and saved width as Download. Select folders or files on the left (or focus one) and click *Plan selected*, or *Plan all
modules*; *Plan organize* is also in the right-click menu. Selections outside a module folder are left out. Every file in what you picked gets a place,
including files you added yourself. A file the app downloaded follows Moodle and your
rules; a file with the same name as one on Moodle follows that one; your own files are placed by a week or a category keyword in their name or folder.
*Layout* in the page header tries a different layout for this plan only; *Names: apply styles* also renames folders and files (and `week_3` to the *Week folder names*,
except in *Keep existing structure*); changing either plans again. The plan shows each module as it will look after it, in the same tree as
your folders, with an arrow from each file's place now to its new place (one colour per destination; point at a file to follow its arrow). Folders get
*new* or *renamed*; each moved file says why it goes there; conflicts are unticked; files it could not place stay where they are, marked *Not placed*;
folders the plan leaves empty are removed. Untick a row to keep it where it is. To change where a file goes, right-click it (*Change destination…*, *Type a path…*, *Keep where it is*, *Back to the plan*), use the pencil, or drag it onto any folder of the plan, new ones included; files the plan left alone can be moved the same way. *Ask*
sends only the names of the unplaced files and the plan's folders to your *Quick questions* model, after the usual confirm, and fills in its suggestions
for you to review. Nothing moves until *Apply* in the header; one *Undo last organize* reverses it all, across every module. Module folders, the notes folder and folders starting with `.`
or `_` are never touched. `files.organize_own` and `files.organize_remove_empty` (Settings › Sync and files) turn off your own files and folder removal.

**Which week?** A week in the file or activity name (`Week 3`, `w03Lab`) wins over Moodle's section, since lecturers often upload into the wrong one;
then a leading lecture number (`03_…`), the section name, the section number. Once a file sits in a `Week N` folder, that folder decides, also for the
Tracker and notes. `studyhall audit` lists files whose folder disagrees.

**Moodle pane.** Each course's files are grouped by Moodle section, titled with the section's own name in Moodle's order (*Section N* or
*General* when it has none). *Settings › Sync and files › Group Moodle files by* switches to *Week number* (`Week N`, with the section name beside
it). This only changes the display; download folders follow *Settings › Organization*.

**Arrows.** Each file still on Moodle has an arrow to the folder it will be saved in (dashed: suggested; solid: your choice; one colour per destination).
Download follows the arrow. Drag a Moodle file onto a folder to download it there; *Change destination…* only moves the arrow; *Arrows* shows every new
file or the selection only. Right-click for new folder, split by week, create notes, rename, move, delete (one file, to the trash). `p` previews without
saving. Folders sort naturally (`Week 2` before `Week 10`).

**Selecting.** Click a row or its round box; Shift selects a range, Ctrl/Cmd toggles one, dragging over empty space selects what it touches, Ctrl/Cmd+A
selects all, Esc clears; long-press on touch screens. The bottom bar and the right-click menu offer the same actions; undoable ones offer *Undo*.

**Background work.** Checking Moodle, downloads and AI jobs run in the background. The line above *Check Moodle* shows what runs; click it to open
*Activity*, which lists every process with its live log (newest first, with *Cancel*) above the changes recent checks found. A download or notes
process is numbered and counts its files (*#3 · 5 downloads · 2 saved · 1 in progress · 2 waiting*); open it to see each file's state. On the Files
page an arrow moves only while its own file downloads, and is dotted while the file waits. Jobs run one at a time: an
action you start goes first, and a Moodle check already running pauses for it and starts again afterwards. Downloads fetch several files at once
(*Settings › Sync*); cancelling or quitting stops at the next safe point: saved files stay, partial ones are removed.

**Keys.** `Ctrl/Cmd K` jump anywhere · `g` then `h f i t c d a y k s` go to Dashboard, Files, AI, Tracker, Calendar, Deadlines, Announcements, Activity
log, Chat, Settings · `Shift R` check Moodle · `[` collapse the menu · `?` help. Files: `d` download, `i` ignore, `u` un-ignore, `p` quick look, `F2`
rename, `m` move, `n` new folder, `g` create notes, `r` mark reviewed. Study: `Ctrl/Cmd S` save, `Ctrl/Cmd Enter` send to the assistant.

## Deadlines and the calendar
A sync reads assignments (due, cut-off, your submission and grade status, extensions), quiz close times and calendar events, and logs moved dates. Tick or
hide each deadline; your ticks survive syncs. A quiz you finished on Moodle counts as submitted; a quiz or activity Moodle does not open to you
(for example another group's) is marked *Not for you*. Neither is ever *Overdue*. Deadlines that look the same (same course, title and time) are
ticked and hidden together. *Overdue* means: not done, not submitted, not hidden, due in the last 14 days; the list, the menu badge, the Dashboard
and the Calendar all use this one rule. The badge is red for overdue and blue for deadlines due in the next 3 days; hover it to see which. Add daily or weekly events in the Calendar, choose an inclusive end date and the displayed IANA time zone.
Occurrences keep their local wall time across daylight-saving changes; nonexistent spring-forward times move forward, and ambiguous fall-back times use
the earlier offset. Edit or delete one occurrence or the whole series from its event panel. Expansion is capped at 512 events per series and the calendar
view covers at most 400 days.

Use *Import .ics* in Calendar to choose a local timetable file. Review new, changed and unchanged events before importing; matching UIDs update in place,
and re-importing the same file does not duplicate entries. Supported recurrence is daily or weekly, with `COUNT` or `UNTIL`, weekly `BYDAY`, and
`EXDATE`; unsupported rules are reported before anything is imported. Files are limited to 1 MB and 500 events. The Calendar page also has a feed link
while the app runs. Apple Calendar subscriptions kept in iCloud are fetched by Apple's servers, which cannot reach `localhost`: subscribe under *On My
Mac*, or export deadlines with `studyhall ics --out deadlines.ics`.

## Study
Pick a module. The work area has four sections (two rows of two), each a stack of tabs; empty sections take no room. Click opens a file in the current
section; drag a file or tab onto another section (or Alt-click / ⧉ for one of its own). Drag the bars to resize (double-click resets). Markdown opens
typeset, with *Edit* and *Both*. *New file* creates a note or text file in the module.

In **Files**, use *Open with default program* from a file's preview or context menu to open it in the operating system's associated application. This is
available for PDFs, common images, Office/iWork/OpenDocument files, text/Markdown/CSV/RTF, ePub, and MP3/MP4/MOV/WAV/M4A. Editable text and Markdown files
open in Study by default; `.tex` files can be edited there.

For a saved `.tex` file, *Compile PDF* uses a locally installed `pdflatex` when available. It disables shell escape, runs with temporary output and opens the
result in a preview; it does not save generated files beside your course material. Save edits first. The compiler reports a clear error if it is not installed
or the document fails to compile.

The **quick menu** above the assistant fits what is open: *Notes for week 3*, *Lectures, all weeks*, *Study guide*, *Audio guide for this note* and *+ Module
notes* (every note of the module as context, cut to fit). Each of the first four shows the plan, the model and where the text goes, then opens what it wrote.
Use *Search note contents* in the file pane to search local notes across all courses or one selected course; results include a text snippet and open directly in
Study. This search does not call a model or send files anywhere.
The **assistant** answers only about what its context list shows: open files (with unsaved edits), files you add, a selection or pasted text. Answers can be
copied, inserted, saved as a note, or proposed as a replacement. Replacement shows a diff and requires confirmation; it is refused if the source changed on
disk or in Study after the answer was generated. Applied changes are still unsaved until you press Save. Its header names the model and where the text goes.

Editing is careful: a save is refused if the file changed on disk after you opened it; the previous version is copied to `<data dir>/backups/` (last 10 per
file); writes are atomic; only UTF-8 text up to 2 MB opens; symbolic links are never followed. Notes you edited are left alone from then on.

## AI
Model requests are accepted only from the **AI** page, the **Study** assistant and the **Chat** page, and nothing is sent until you press Create, Send or
Ask. PDFs are turned into text once per version, only when needed, and kept in `<data dir>/cache/text/` (pruned after 120 days), never in your folder.

- **Create › Notes** (per module or all): always through an editable plan with a token estimate. *Per week*: one note per week for lectures and workshop
  summaries (`Notes/Lectures/Week 03.md`); *per category (whole term)*: one note per category (`Notes/Lectures/Lectures - all weeks.md`), from the weekly
  notes when they are up to date, else from the files in parts with a merge. Code stubs and coursework notes stay one per file; deadlines found in
  coursework notes go to the Calendar once each. *Settings › AI and audio › Generated notes format* keeps Markdown by default or opts into standalone `.tex`
  notes and study guides; code stubs and audio scripts retain their own formats. *Rewrite existing* writes a note again (the old text is kept as `.bak`).
- **Slides without readable text** (*Settings › AI*, `notes.pages.mode`, off by default): with *Describe them from a page image*, pages that have no text,
  very little, or garbled text (diagrams, scans, broken fonts) are drawn to a picture and described by the **Slide images** model; the description is
  inserted at that page, so the notes cite it as (p.N). Needs `[pdf]` and a model that can see: an OpenAI-compatible vision model (LM Studio, Ollama,
  vLLM) or the Anthropic API. The confirm always names that model and the number of pictures. Each page is described once (kept in
  `<data dir>/cache/pages/`; delete it to describe again). Up to `notes.pages.max_pages` (30) pages per file.
- **Create › Study guide**: a study guide for a module (task `guide`), from its notes and files.
- **Create › Audio guide**: two visible steps. First a spoken script of a note or guide (task `audio_script`; maths read in words; in the language of
  *Settings › Voice*), saved as `<module>/Notes/Audio/<name> - script.md` (edit it before it is spoken). Then speech, saved as `.mp3` or `.wav` beside it.
  Long scripts are cut into pieces and cached, so a cancelled run resumes. The time shown beforehand is measured per engine (*Test voice* updates it).
  Voice: Kokoro, as a server (Docker: `docker compose --profile voice up -d`, also while the app runs) or inside the app (the `[audio]` extra:
  Python 3.10 to 3.12, `ffmpeg` for MP3); install details are in the README (*Optional parts*). Voice, speed, language and length are in
  *Settings › Voice*.
- **Chat with the course**: the Study assistant on the AI page. **Library** lists what was generated, plays audio and removes calendar deadlines.
  **Prompts** has selectable per-task generation templates that can be edited (kept in `<data dir>/prompts/`; *Reset* restores the built-in). The Study
  assistant also offers *Tidy*, *Explain*, *Quiz me* and *Hints* prompt presets.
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
Settings is grouped by goal: Setup (connections and followed courses), Organization (where downloads go: layouts and per-course rules), Sync and files, AI and audio (models,
notes, chat and voice), and App (theme, accent colour, tint and gradient, text size, animations, menu, start page, startup options, version and data paths).
Appearance choices apply at once and are kept in the browser. *Accent colour* offers eight presets or any colour; *Tint* carries it into backgrounds,
lines, selection and muted text (0% is the plain look); *Gradient* blends a second colour across the window. *Reset colours* restores the defaults. Each section shows its common settings in cards; rarer ones sit under *Advanced* in the same
card. Search finds settings across sections, including per-task model options. Every change, including Organization categories, rules and course settings,
waits in one bar at the bottom (*N unsaved changes*, Discard, Save changes); settings marked *restart* say when they take effect. **Presets** (Setup) change
several settings at once (weekly lectures and workshops, content type first, keep my folders, consistent names, gentle on Moodle, fast downloads): they
list each change before it joins the unsaved changes. A saved category list is used as it is, so renaming or removing a built-in category sticks.
Guided setup opens the quick start. For the Moodle address, pick your university from the list, paste any Moodle page, your university's full name (*Lancaster University*, not just *Lancaster*) or even the student portal; the app
asks the site and saves the real address (or says it is not Moodle). Other portals can be mapped with `site_aliases` in config.json. **Setup** shows each connection and its actions: Moodle, the study folder, the AI model (API key, Claude token,
*Test Claude Code*), the voice (*Test voice*) and the calendar feed. Courses lists every course Moodle has for you: a course is followed when a folder starts with its
module code; others (earlier years, no code) can be followed from the list, and a course you are not enrolled in can be added by its address
(`…/course/view.php?id=123`) if Moodle lets you open it. Module folders may sit in year folders (`Y1`, `Year 2`); a followed course is offered a folder in its
year (the level digit of its code, else its start date), and *Follow all* does this for every course. Moving the study folder up or down a level keeps records.
*Browse…* lists folders to click through (in Docker: `/study`, `/projects` and, if you let it, your home folder); type a path and press Tab to complete it. In *AI models*, a task using a server or command also has a time limit, and for
servers *Thinking* and *Answer cap* (default, on, off). Per-task `key_file`, `key_env`, `executable` and `env` (environment for a
model command) remain `config.json`-only.

The Tracker also has per-course to-dos. Add a title, optional due date and optional web link; complete, edit or delete them independently of the manual
*Reviewed* marks. Opening a file never marks it reviewed.

## Optional parts
For installs from the code (`start.py`, `serve`). The Mac app needs none of this: *Settings › Add-ons* installs Claude Code and the voice.
Everything here is optional; the app says what is missing when you use a feature that needs it. `start.py` installs into `.venv`, so add extras
with that Python: `.venv/bin/python -m pip install -e ".[audio]"` (Windows: `.venv\Scripts\python -m pip install -e ".[audio]"`).

| Part | For | Install | Notes |
|---|---|---|---|
| `[pdf]` (pymupdf) | reading PDFs for notes, slide images | installed by `start.py` | without it, notes use text files only |
| Claude Code | Chat with Claude Code; notes on your Claude plan | *Settings › Add-ons* or [Anthropic's installer](https://docs.anthropic.com/en/docs/claude-code), then run `claude` once to sign in | or use an API key / another model instead |
| Kokoro add-on | audio guides, no Docker | *Settings › Add-ons › Kokoro voice* | about 1.2 GB in the data folder; the app runs it when needed; MP3 without ffmpeg |
| Model server | notes, chat, assistant on this computer | [Ollama](https://ollama.com), [LM Studio](https://lmstudio.ai) or llama.cpp | address `http://localhost:<port>/v1` |
| Voice server (Kokoro) | audio guides | `docker run -d -p 127.0.0.1:8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu` | set *Settings › Voice › Voice server address* to `http://localhost:8880/v1`; about 1.5 GB of memory |
| `[audio]` (Kokoro in the app) | audio guides, no server | the pip command above | Python **3.10 to 3.12** only; installs PyTorch (large; on Linux install the CPU build first: `pip install torch --index-url https://download.pytorch.org/whl/cpu`); downloads the voice model (about 330 MB, Hugging Face) on first use; Japanese and Chinese also need `pip install "misaki[ja]"` or `"misaki[zh]"` |
| `ffmpeg` | MP3 audio from `[audio]` | `brew install ffmpeg`, `apt install ffmpeg`, `winget install ffmpeg` | without it, audio is saved as WAV |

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
