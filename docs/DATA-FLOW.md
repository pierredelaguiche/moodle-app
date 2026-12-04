# Data flow and protections

## Where data lives
| What | Where | Protection |
|---|---|---|
| Course files, notes, guides, audio | your study folder | ordinary files you own; the app writes only inside it |
| Database (files, deadlines, announcements, activity log, usage) | app home, `studyhall.db` (`moodle_app.db` in installs from before the rename) | your user account only; keep it out of sync services you do not trust |
| Settings | app home, `config.json` | mode 0600; never holds secrets |
| Moodle token | app home, `token` (or `MOODLE_TOKEN`) | mode 0600; never returned by the API |
| Model API key, Claude token | app home, `.llm_key`, `.claude_token` (or the environment) | mode 0600; never returned by the API |
| Page access token | app home, `web_token` | mode 0600; needed by every `/api` call |
| Deleted files | the system Trash (Docker: `data/trash`) | one regular file at a time; symlinks are never followed |

The app home is `~/Library/Application Support/studyhall` (macOS), `~/.local/share/studyhall` (Linux) or `%APPDATA%\studyhall`
(Windows), unless `STUDYHALL_HOME` or `--home` says otherwise.
Windows has no mode 0600: there the files rely on the permissions of your user profile (your account, administrators and the system).

## What leaves this computer
| To | What | When |
|---|---|---|
| Your Moodle | the token; requests that only read | Check Moodle, downloads, course list, sign-in |
| The model you chose for a task | the text of the files or chat you confirmed | only after a confirm that names the model and says whether it is on this computer |
| The voice engine you chose | the audio script | only after the same kind of confirm |
| Hugging Face (`[audio]` only) | nothing of yours: it downloads the Kokoro voice model | the first audio guide made inside the app |
| Nothing else | no telemetry, no update checks, no analytics | |

A model or voice engine on this computer (`localhost`, or ticked *On this computer*) keeps the text here. Claude, OpenAI-compatible
servers elsewhere and remote voice engines receive it under their own terms. Check your institution's rules before sending course material.

## Who can reach the app
- It listens on `127.0.0.1` only (Docker: published on `127.0.0.1`). Other computers cannot connect.
- Every `/api` call needs the access token, and the `Host` header must be local, which blocks DNS rebinding.
- Model and voice endpoints are allowed per page (`Handler.LLM_ALLOW`), so a page cannot reach an endpoint it does not use.
- The calendar feed (`/calendar.ics`) needs its own random key and shows only deadlines and your events.
- The page has a strict Content Security Policy and builds its DOM with `textContent` only. Announcement HTML is reduced to text.

## Running more than one copy
Only one copy may write to a data folder at a time. The app holds a writer lease (`moodle-app.writer`) and refuses to start while another
copy on another side of a container or computer boundary is using the same folder; see *Container* in [ARCHITECTURE.md](ARCHITECTURE.md).
