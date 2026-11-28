# Pyro Studio

Local-first production studio for German fireworks Shorts in the look of the channel MESC. It takes one raw recording of you talking and directs a finished 1080x1920 Short: a Claude director reads the transcript and frames of your footage, decides which pictures belong (and which do not), fetches product photos, retailer logos and licensed stock footage, builds MESC graphics and captions, cuts about every 1.2 seconds with matching transitions, adds sound effects and music from the curated collection, improves speech and picture, and checks its own result with measurements and an independent vision review.

```
uv sync --system-certs
uv run python -m pytest                      # fast suite
uv run python -m pytest -m slow              # real renders, including the 13-step end-to-end test
uv run python -m pyro_studio.studio projects # the studio window
uv run python -m pyro_studio.cli --project projects/my_short direct raw.mp4 projects/my_short/short.mp4 --rounds 3 [--brief "keine Memes"] [--no-llm]
```

`direct` runs render, review, improve for at least three rounds and writes metrics, review and a contact sheet per round to `projects/my_short/evidence/`. Results on the two supplied recordings are in `docs/evidence/README.md`.

Needs `ffmpeg` and `node` on PATH, the HyperFrames renderer (installed once by media-house's `scripts/setup_hyperframes.py`), a Groq key for speech recognition and an OpenRouter key for the director, the vision checks and the review (names in `CLAUDE.md`; keys are read from media-house's `.env`, never printed). Without keys, `--no-llm` and a project that already has a transcript run offline.

Other commands: `make` (the older single-pass pipeline), `chat "request"` (plain-language edit, one undo step, now with all scene operations), `review`, `evaluate`, `ai-usage`, `undo`, `redo`, `fetch-footage`, `fetch-image`. For coding agents: `python -m pyro_studio.mcp_server projects drafts library` and `CLAUDE.md`.

Docs: `docs/DIRECTOR.md` (how a Short is directed), `docs/RENDERING.md`, `docs/COMPONENTS.md` (39 graphics), `docs/API.md` (examples), `docs/ARCHITECTURE.md`, `docs/PROJECT_SCHEMA.md`, `docs/TECHNICAL_DECISIONS.md`, `docs/REFERENCE_ANALYSIS.md` (the reference Shorts and the targets), `docs/REQUIREMENTS_AUDIT.md` (every requirement with its status and evidence), `docs/BACKLOG.md` (what is still weak).
