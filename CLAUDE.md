# Struffle

One local app for YouTube Shorts, long-form videos and scheduled uploads. The build plan is `../notes/PLAN.md` (private, outside the repository, so a fresh clone has none; older paths in it say `clipforge`, `jobs/` and `neural`): if it is there, read it before starting work and do **one phase per session**, in order.

## Map
- `scripts/struffle/`: the Python package. `scripts/run_all.sh`: the overnight batch. `remotion/src/`: the Remotion compositions. `ui/`: the web page. `tests/`: Python tests. `docs/guide.md`: commands, API and how to change the look.
- `library/`: outputs. `models/`, `assets/`, `paintings/`, `samples/`: local files. None are in git.
- `../voice-lab/`: Indic TTS with its own venv, called by `scripts/struffle/voice.py`. Don't edit.
- `../openshorts/`, `../videolingo/`: third-party sidecars. Don't edit; call them only over their APIs (Phase 5).
- `../_archive/`: old v5 and Autotube pipelines. Read-only reference; never import from it.
- `episodes/<series>/`: storyboards for `struffle episode`, not in git. A series may have its own `CLAUDE.md`: follow it when touching that folder.

## Commands (run in this folder)
- Tests: `.venv/bin/python -m pytest -q`. On this machine `uv run pytest` fails through a shell wrapper, so use the venv python.
- Real check (voice, captions, renders, no AI): `.venv/bin/python tests/smoke.py`. GitHub runs the tests and this on Mac, Windows and Linux after every push.
- Install deps: `uv add <pkg>`, then `uv sync`.
- CLI: `uv run struffle --help` (setup, serve, make, landscape, paint, episode, batch, script, ideas, scout, strategy, auth, publish).
- UI (in `ui/`): `npx tsc --noEmit`, `npx vitest run`, `npm run build`.
- Remotion preview: `cd remotion && npx remotion studio`.

## Rules
- **Start every phase by reading the files it touches.** Begin in plan mode and state which files you will change before editing.
- **Works on Mac, Windows and Linux.** Start npm and npx with `make.run_node`, read and write text with `encoding="utf-8"`, save paths with `.as_posix()`, and draw text with Remotion, not ffmpeg.
- **Smallest change that works.** Reuse the existing stage modules. Don't rewrite working logic, don't add abstractions "for later", don't add Docker, n8n, Postgres, Redis or Celery.
- **The CLI must keep working** after every phase. The API and UI call the same functions.
- **One job at a time.** The Mac has 24 GB shared by the LLM, TTS, whisper and Remotion. Never render in parallel.
- **Libraries:** check current docs (context7) before writing code against FastAPI, the Google API client, Remotion, Vite, Tailwind or shadcn/ui.
- **Secrets** live in `.env` and `.secrets/` (gitignored). Never print, log or commit them. The UI may accept a key, but it must never show, return or log one.
- **Anyone can download this.** No personal names, handles, channels, topics, music or `/Users/...` paths in tracked files. Personal values live in `.env`, `channels.toml` and `topics.txt` (gitignored). Tests must pass on a fresh clone.
- **AI calls** go through `scripts/struffle/llm.py` (`ask`), so every provider works. Never call one provider directly.
- **YouTube:** uploads are `private` (with `publishAt` when scheduling). The one exception is the UI's Upload window with Visibility set to Public, which asks "Make it public?" first (the API needs `confirm: true`). Ask the user before the first real upload of a session and before anything else goes public. Never delete a video on YouTube.
- **Files:** move, don't delete. Never delete anything in `library/`, it holds finished videos.
- **Each new piece of logic gets a small test** in `tests/`. Mock network, LLM, TTS and render calls in tests.
- **Finish a phase** only when its "Done when" in `../notes/PLAN.md` passes. Then tick it in `../notes/PLAN.md`'s Progress list and add one line under it with anything the next phase must know.
- If a step needs a decision the plan doesn't answer (made-for-kids setting, channel names, a failing audit), stop and ask the user.

## Style
Match the existing code: short functions, plain names, a one-line docstring per module, comments only for the why. Plain, short English in docs and UI text.
