# Pyro Studio: instructions for coding agents

Local-first Python 3.13 application that turns a talking-head recording plus assets into an explanatory fireworks Short (1080x1920). Read `docs/ARCHITECTURE.md`, `docs/PROJECT_SCHEMA.md` and `docs/TECHNICAL_DECISIONS.md` first.

## Commands (Windows, behind a TLS-inspecting proxy)

```
uv sync --system-certs
uv run python -m pytest            # fast suite
uv run python -m pytest -m slow    # real HyperFrames render, about 20 s
uv run ruff format . && uv run ruff check .
uv run python -m pyro_studio.cli --project projects/<name> <command>
```

Use `python -m pytest`, not `pytest.exe`: Windows application control blocks some executables. mypy cannot start on this machine (blocked compiled library), so strict typing is unverified; do not claim it passed.

## Rules

- The project document (`project/models.py`) is the single source of truth. Change it only through validated operations in `project/operations.py`, each with an inverse. Never write editing decisions anywhere else.
- Spoken text is never invented. A story segment must reference existing transcript word ids; `validate_speech_rule` enforces it.
- Text on screen that states a fact (number, price, category) must be spoken near the moment it appears; `quality/checks.py` fails the build otherwise. Fix spelling of names only through `creative/lexicon.py` with a source.
- Third-party material keeps `source_url`, `creator`, `license` and a visible credit (`assets/fetch.py`, TD-12). A credit is not a licence; QC warns when the licence is not open.
- Original media is never modified. Secrets come from environment variables, never from files in the repo or logs.
- Graphics are HTML and GSAP rendered by the HyperFrames install that media-house keeps in `%LOCALAPPDATA%` (`graphics/hyperframes.py`). Never judge a graphic by its code: render a snapshot or video and look at the frames.
- Audio is synthesized (`audio/synth.py`) or user supplied; do not add music or sound files without a licence record.

## Workflow

- Commits follow commitlint (conventional commits, body lines at most 100 characters); husky runs it. Group commits by feature and run the tests before committing.
- Work in a git worktree or branch when another agent edits the same files.
- Do not edit `../media-house` or `../pyro-meme-factory`; reuse through their contracts or port code with tests.
- Helper scripts for development live in `scripts_dev/`.

## Where things are

`project/` model, operations, store. `studio/` PySide6 window and its Qt-free model. `agents/` sandbox and agent adapters. `ai/` model registry, router, ledger. `agent_tools.py` and `mcp_server.py` the tools for agents. `speech/` Groq transcription and phrase planner. `render/` cut list, voice render. `creative/` scene plan, rule-based planner, build pipeline, lexicon. `graphics/` components and composition builder. `audio/` synth and mix. `quality/` checks. `assets/` fetch, cutout, textures.
