# Pyro Studio: instructions for coding agents

Local-first Python 3.13 application that directs a finished 1080x1920 fireworks Short in the MESC look from a raw talking-head recording. Read `docs/DIRECTOR.md`, `docs/ARCHITECTURE.md`, `docs/PROJECT_SCHEMA.md` and `docs/TECHNICAL_DECISIONS.md` first. Repo skills are in `.claude/skills/` (render-and-review, edit-the-plan, add-graphic-skin, assets-and-licences, windows-quirks).

## Commands (Windows, behind a TLS-inspecting proxy)

```
uv sync --system-certs
uv run python -m pytest            # fast suite
uv run python -m pytest -m slow    # real renders (about 2 minutes), includes tests/test_end_to_end.py
uv run ruff format <files> && uv run ruff check .
uv run python -m pyro_studio.cli --project projects/<name> direct raw.mp4 out.mp4 --rounds 3
```

Use `python -m pytest`, not `pytest.exe`: Windows application control blocks some executables. mypy cannot start on this machine (blocked compiled library), so strict typing is unverified; do not claim it passed. Keys (names only): `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, loaded by `ai/session.py` from media-house's `.env` (`MEDIA_HOUSE_SECRET_*`); never print or commit values.

## Rules

- The director plan (`director/plan.py`, `project.director_plan`) is the single source of truth for scenes, graphics, sounds, effects and transitions. Change a project only through validated operations in `project/operations.py` and `project/plan_ops.py`, each with an inverse. Manual overrides (actor `user`) are never replaced by an AI actor.
- Spoken text is never invented. Numbers on screen must be spoken (`fact_violations`) or come from a source recorded with its provenance (`knowledge.py`). Fix spelling of names only through `creative/lexicon.py` with a source.
- Third-party material keeps `source_url`, `creator`, `license` and a visible credit (`assets/`, TD-12, TD-17). A credit is not a licence. Music: only the curated YungBrooke set (owner states permission) or user uploads. Never commit audio or video; `library/assets/` and `references/` are git-ignored.
- Original media is never modified. Secrets come from environment variables.
- Graphics are skins (`graphics/skins/*.js`, ported from media-house, plus `mesc_*`) rendered in ONE transparent HyperFrames layer (`graphics/overlay.py`). Never judge a graphic by its code: render and LOOK at the frames. Metrics and QC alone missed most real defects.
- Sound cannot be heard here: judge by measurements and say so.
- Do not edit `../media-house` or `../pyro-meme-factory`; port code with attribution and tests.

## Workflow

- Commits follow commitlint (conventional commits, header and body lines at most 100 characters); husky runs it. Group commits by feature; run `ruff format` on your files, `ruff check` and `python -m pytest` before committing; commit only your own files (`git commit -- paths`).
- Bash heredocs mangle some content: write files with the Write tool and edit with Python scripts that assert `str.count(old) == 1`.
- Helper scripts for development live in `scripts_dev/` (`run_loop.py`, `sheet.py`, `catalogue_preview.py`, `benchmark.py`, `ref_*.py`).

## Where things are

`director/` plan, rules, llm, repair, execute, resolve, scene, edit_plan, analyse, review, loop. `render/` shots, assemble, background, face, vfx, cut. `graphics/` overlay, catalogue, skins, fonts. `assets/` library, providers, stock, recognise, fetch. `audio/` music_library, sfx_library, mix, synth. `quality/` rhythm, pixel_qc, checks. `project/` models, operations, plan_ops, versions, store. `creative/` older planner, chat_edit, plan_actions, learning. `ai/` router, cache, benchmark, session. `agents/` sandbox, adapters, sessions. `studio/` window, panels, plan_model, model. `orchestrator.py`, `knowledge.py`, `resolve_export.py`, `visibility.py`, `speech/`.
