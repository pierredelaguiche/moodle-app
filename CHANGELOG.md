# Changelog

## Unreleased
Needs a Docker rebuild (`docker compose up -d --build`); pymupdf is already in the image.

### AI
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
- `Dockerfile`, `compose.yaml`, `.env.example`: the app with PDF reading and Claude Code, the study folder mounted, data in `./data`, the port on 127.0.0.1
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
