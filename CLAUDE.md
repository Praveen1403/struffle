# yt: struffle

One local app (`struffle/`) for YouTube Shorts, long-form videos and scheduled uploads. The build plan is [PLAN.md](PLAN.md): read it before starting work and do **one phase per session**, in order.

## Map
- `struffle/`: the app. The Python package is `clipforge` (`struffle/clipforge/`), the Remotion compositions are in `struffle/remotion/src/`, outputs go to `struffle/jobs/`, and the UI will be in `struffle/ui/`.
- `voice-lab/`: Indic TTS with its own venv, called by `clipforge/voice.py`. Don't edit.
- `openshorts/`, `videolingo/`: third-party sidecars. Don't edit; call them only over their APIs (Phase 5).
- `_archive/`: old v5 and Autotube pipelines. Read-only reference; never import from it.
- `struffle/my-series/`: has its own `CLAUDE.md` with series rules. Follow them when touching that folder.

## Commands (run in `struffle/`)
- Tests: `.venv/bin/python -m pytest -q`. On this machine `uv run pytest` fails through a shell wrapper, so use the venv python.
- Install deps: `uv add <pkg>`, then `uv sync`.
- CLI: `uv run clipforge --help` (make, paint, neural, batch, script, ideas).
- Remotion preview: `cd remotion && npx remotion studio`.

## Rules
- **Start every phase by reading the files it touches.** Begin in plan mode and state which files you will change before editing.
- **Smallest change that works.** Reuse the existing stage modules. Don't rewrite working logic, don't add abstractions "for later", don't add Docker, n8n, Postgres, Redis or Celery.
- **The CLI must keep working** after every phase. The API and UI call the same functions.
- **One job at a time.** The Mac has 24 GB shared by the LLM, TTS, whisper and Remotion. Never render in parallel.
- **Libraries:** check current docs (context7) before writing code against FastAPI, the Google API client, Remotion, Vite, Tailwind or shadcn/ui.
- **Secrets** live in `struffle/.env` and `struffle/.secrets/` (gitignored). Never print, log or commit them, and never put them in the UI.
- **YouTube:** uploads are `private` (with `publishAt` when scheduling). The one exception is the UI's Upload window with Visibility set to Public, which asks "Make it public?" first (the API needs `confirm: true`). Ask the user before the first real upload of a session and before anything else goes public. Never delete a video on YouTube.
- **Files:** move, don't delete. Never delete anything in `struffle/jobs/`, it holds finished videos.
- **Each new piece of logic gets a small test** in `struffle/tests/`. Mock network, LLM, TTS and render calls in tests.
- **Finish a phase** only when its "Done when" in PLAN.md passes. Then tick it in PLAN.md's Progress list and add one line under it with anything the next phase must know.
- If a step needs a decision PLAN.md doesn't answer (made-for-kids setting, channel names, a failing audit), stop and ask the user.

## Style
Match the existing code: short functions, plain names, a one-line docstring per module, comments only for the why. Plain, short English in docs and UI text.
