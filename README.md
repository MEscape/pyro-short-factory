# Pyro Studio

Local-first production studio for explanatory fireworks Shorts. It takes a raw recording of you talking, finds the products you name, fetches their verified photos, and builds a 1080x1920 Short with animated graphics, spoken-word captions, music and effects, then checks its own quality.

```
uv sync --system-certs
uv run python -m pytest                      # fast suite
uv run python -m pytest -m slow              # real renders
uv run python -m pyro_studio.studio projects # the studio window
uv run python -m pyro_studio.cli --project projects/my_short make raw.mp4 projects/my_short/short.mp4     [--payoff-url <clip of the product being fired>]
```

Needs `ffmpeg` and `node` on PATH, the HyperFrames renderer (installed once by media-house's `scripts/setup_hyperframes.py`), a Groq key for speech recognition (`GROQ_API_KEY`) and an OpenRouter key (`OPENROUTER_API_KEY`) for chat editing and review. Everything else runs locally.

Other commands: `chat "request"` (plain-language edit, one undo step), `review` (independent model review), `evaluate` (facts, captions, pacing, cost), `ai-usage`, `undo`, `redo`, `fetch-footage`, `fetch-image`. For coding agents: `python -m pyro_studio.mcp_server projects drafts library` and `CLAUDE.md`.

See `docs/` for the architecture, schema, decisions, AI routing, agent integration, evaluation and the honest list of what is not done (`docs/BACKLOG.md`).
