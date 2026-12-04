# User guide

Short version: open the app, answer four questions, press *Download*. **Help** in the app has the same quick start and the keyboard shortcuts.

## Getting started
Not installed yet? See [Which one should I use?](../README.md#which-one-should-i-use). The pictures are the Mac app.

**1. Pick your university** from the list and press *Continue*. Not listed? Paste the address of any page of your Moodle.

![Step 1: which university](img/start-1-university.png#gh-light-mode-only)
![Step 1: which university](img/start-1-university-dark.png#gh-dark-mode-only)

**2. Sign in to Moodle.** A login window opens and closes by itself when you are in. Studyhall never sees your password.
Password manager not filling in? Use its app (1Password: ⌘\) or copy and paste. (*Use my browser instead* does not finish yet: a known issue.)

![Step 2: sign in](img/start-2-signin.png#gh-light-mode-only)
![Step 2: sign in](img/start-2-signin-dark.png#gh-dark-mode-only)

**3. Choose a study folder.** *Documents/Studyhall* is created for you. Already have course folders? *Choose…* that folder: files you
already have are not downloaded again.

![Step 3: study folder](img/start-3-folder.png#gh-light-mode-only)
![Step 3: study folder](img/start-3-folder-dark.png#gh-dark-mode-only)

**4. Press *Check Moodle and see my files*.** Left: Moodle. Right: your folders. Arrows show where each new file will go. Nothing downloads
until you press *Download all new* or tick files and press *Download*.

![Files after the first check](img/start-4-files.png#gh-light-mode-only)
![Files after the first check](img/start-4-files-dark.png#gh-dark-mode-only)

**Optional:** *Settings › Add-ons* installs Claude Code (AI notes and chat) and a voice for audio guides, and finds a local AI app if you have one.

![Settings › Add-ons](img/start-5-addons.png#gh-light-mode-only)
![Settings › Add-ons](img/start-5-addons-dark.png#gh-dark-mode-only)

## If you get stuck
**Which Mac do I have?** Apple menu › *About This Mac*. *Chip: Apple M…* → the Mac app. *Processor: Intel* → the code version (README).

**macOS will not open the app.** In Terminal: `xattr -d com.apple.quarantine /Applications/Studyhall.app`, then open it again. Or open it
once, then *System Settings › Privacy & Security* › *Open Anyway* (macOS 14 and earlier: right-click the app › *Open*). Only the first time.

**Signing in from a browser** (Windows, Linux). After you log in, Moodle tries to open an address starting
`moodlemobile://`. Copy it, paste it into the app, press *Connect*. Can't find it? Press *I cannot find that address*.

**"Moodle signed you out".** Press *Sign in again* in the sidebar.

**Study folder "not found".** In *Settings* the folder must exist already: create it first, then choose it.

**Does it change anything on Moodle?** No. It only reads, like the Moodle phone app.

**Does AI cost money?** The app is free. AI needs a Claude plan (Pro or higher), an Anthropic API key (pay per use), or a free model on your
computer (*Settings › Add-ons › Local AI*). Check your university's rules before sending course material to an online model.

**Where is my data?** Files: your study folder. Settings and database: *Settings › App* shows the place. Deleting the app deletes neither.

**Update:** download the [latest release](https://github.com/pierredelaguiche/studyhall/releases/latest) and replace the app. Your files and
sign-in stay. **Remove:** remove add-ons in *Settings › Add-ons*, then delete the app (and the data folder, if you want).

**Still stuck?** *Help › If something goes wrong*, or [report it](https://github.com/pierredelaguiche/studyhall/issues) with what you pressed and what the app said.

## Files
- **Download.** Tick files (or *Download all new*). Unticked files stay listed as *New*. *Ignore* hides one for good.
- **Where files go.** Follow the arrow: dashed is the suggestion, solid is your choice. Drag a file onto a folder, or right-click ›
  *Change destination…*. *Settings › Organization* sets the default layout (by week, by type, Moodle's sections, flat, or keep yours).
- **Safe by default.** A file you already have is not downloaded again. Files you move are followed. A changed file keeps its old version in
  `_old_versions/`. Changing a setting never moves existing files.
- **Zip files.** A zip whose folder already exists counts as downloaded. Right-click a zip › *Extract here* to unpack it beside the zip.
- **Organize** (top of Files) tidies folders you already have. Press *Plan all modules* (or select some and *Plan selected*), check the arrows, untick what should stay, press
  *Apply*. *Undo last organize* reverses all of it.
- **Focus** on a folder (right side) to work on just that folder: the Moodle list, *Download all new* and Organize then cover only it.
- **Week numbers.** "Week 3" in a file name beats the Moodle section it was put in. `studyhall audit` lists files in the wrong week folder.
- Right-click anything for more. `p` previews a file. Delete sends one file to the trash.

**Background work.** Checks, downloads and AI run one at a time in the background. The line above *Check Moodle* shows what runs; click it to
watch or cancel. Cancelling keeps what was saved.

## Deadlines and the calendar
Deadlines come from Moodle on each check: assignments, quizzes and events. Tick one when done; ticks survive checks. *Overdue* means not done,
not submitted and due in the last 14 days. The menu badge is red for overdue and blue for due within 3 days.

In *Calendar* you can add your own repeating events and *Import .ics* (your timetable). For Apple Calendar, subscribe under *On My Mac*, not
iCloud (iCloud cannot reach your computer).

## Study
Pick a module. Open files side by side (drag tabs between up to four panes). Markdown shows formatted; press *Edit* to change it. *New file*
adds a note.

The **quick menu** makes notes for a week, all lectures, a study guide, or an audio guide. Each shows what it will send and to which model
before anything runs. The **assistant** answers about the files open in its context list only. Changes it suggests show as a diff; nothing
is saved until you press Save.

Saves are careful: a save is refused if the file changed on disk, and the last 10 versions are kept in the data folder's `backups/`.

## AI
Nothing is sent until you press Create, Send or Ask, and every confirm names the model and says whether the text leaves your computer.

- **Notes:** per week or for the whole term, from an editable plan with a cost estimate. *Rewrite existing* keeps the old note as `.bak`.
- **Study guide:** one per module, from its notes and files.
- **Audio guide:** first a script you can edit, then speech saved as MP3 beside it. Needs a voice (*Settings › Add-ons › Kokoro voice*).
- **Chat:** *Claude Code* works inside a folder and can read (or, if you allow, edit) its files. *Model chat* uses only files you add.
- **Library** lists what was made; **Prompts** lets you edit the instructions behind each task.

Pick a different model per task in *Settings › AI and audio*; *Test* checks each one. Details in [Reference](#models).

## Settings
Grouped by goal: *Setup* (Moodle, folder, AI, voice, courses), *Organization* (where files go), *Sync and files*, *AI and audio*,
*Add-ons*, *App* (look, start page, data folder). Search finds any setting. Changes wait in the bar at the bottom until *Save changes*.
*Presets* change several settings at once and list them first.

**Courses.** A course is followed when a folder in your study folder starts with its module code. Follow others from the list.

**Stopping.** *More › Stop Studyhall*, or quit the Mac app.

## Reference
For power users and installs from the code.

### Models
*Settings › AI and audio* has a default model and one row per task (notes, guide, audio script, chat, ask, slide images). In `config.json`:

    "llm": {"provider": "auto", "model": "haiku",
            "tasks": {"guide": {"model": "sonnet"},
                      "audio_script": {"provider": "openai_compat", "base_url": "http://localhost:11434/v1", "model": "qwen3:14b"},
                      "chat": {"provider": "cli", "command": ["opencode", "run", "{prompt}"]}}}

| Provider | Uses | Options |
|---|---|---|
| `auto` (default) | an Anthropic API key if set, else the signed-in `claude` command | `model`, `stop_at` |
| `claude_cli` | the signed-in `claude` command | `model`, `executable`, `stop_at` |
| `claude` | the Anthropic API | `model`, `key_file`, `key_env`, `base_url` |
| `openai_compat` | Ollama, LM Studio, llama.cpp, vLLM, hosted APIs | `base_url`, `model`, `key_env` or `key_file`, `local` |
| `cli` | any command that prints an answer; `{model}`, `{system}`, `{prompt}` are filled in, no shell | `command`, `model`, `local`, `env`, `timeout` |

- A `localhost` address counts as on this computer; set `"local": true` when the address cannot tell. Keys never go in `config.json`.
- *Slides without readable text* (`notes.pages.mode`, off): describes pictures of text-less slides with a vision model, up to 30 pages a file.
- With the `claude` command, runs stop at `llm.stop_at` (80%) of your 5-hour or 7-day limit.

### More settings
- Organization: category names, keywords, rules, catch-all folder, week names, name styles, per-course overrides. Unknown files go to the
  catch-all rather than being guessed.
- Zip: `files.zip_extracted`, `files.zip_search_depth` (4). Organize: `files.organize_own`, `files.organize_remove_empty`.
- Add-ons: installers and packages under `addons` in `config.json`. Portals: `site_aliases`.
- Calendar import: daily or weekly rules, up to 1 MB and 500 events. *Compile PDF* for `.tex` needs `pdflatex`.

### Optional parts (code version)
The Mac app needs none of these. Install extras with the app's Python: `.venv/bin/python -m pip install -e ".[audio]"`.

| Part | For | Install |
|---|---|---|
| `[pdf]` | reading PDFs (`studyhall status` says if it works) | installed by `start.py`; included in every download |
| `[tls]` | uses the system's certificates for HTTPS (`studyhall status`: `certificates:`) | included in every download; rarely needed from code |
| Claude Code | notes and chat on your Claude plan | *Settings › Add-ons*, then sign in once |
| Kokoro add-on | audio guides | *Settings › Add-ons* (about 1.2 GB) |
| Model server | AI on your computer | [Ollama](https://ollama.com), [LM Studio](https://lmstudio.ai), llama.cpp |
| Voice server | audio guides via Docker | `docker run -d -p 127.0.0.1:8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu`, then set the voice address to `http://localhost:8880/v1` |
| `[audio]` | Kokoro inside the app | Python 3.10–3.12; large (PyTorch); `ffmpeg` for MP3 |

### Commands
| Command | What it does |
|---|---|
| `serve [--port N] [--open tab\|window\|none]` | the web interface |
| `init`, `token`, `courses`, `status` | setup and inspection in the terminal |
| `sync [--only files,deadlines,announcements] [--course X] [--if-due]` | check Moodle |
| `pending`, `download --all` | list or download new files |
| `deadlines [--all]`, `announcements [--unread --full]`, `history`, `digest` | what the last check found |
| `ics [--out FILE]` | deadlines as a calendar file |
| `audit [--fix]` | files in the wrong week or category folder |
| `llm-check [--task T]` | test a model |
| `notes MODULE [--what …] [--group week\|term] [--week N] [--dry-run] [--yes]` | notes from the terminal, same confirm |
| `probe` | read-only check of what your Moodle sign-in can do |

**Keys:** `Ctrl/Cmd K` jump anywhere · `g` then a letter to change page · `Shift R` check Moodle · `?` help. Files: `d` download, `i` ignore,
`p` preview, `F2` rename, `m` move, `n` new folder.
