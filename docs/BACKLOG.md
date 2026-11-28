# Prioritized Backlog

P0 = blocks everything, P1 = needed for M1, P2 = needed for a usable studio, P3 = later. Status is `todo` unless stated.

## P0 — Phase 0b (verification)

1. ~~Commit a snapshot of `pyro-meme-factory`~~ done 2026-11-28 (20 commits, not pushed yet).
2. Run media-house tests and `scripts/check.py` on a copy or snapshot; record result and duration.
3. Run pyro-meme-factory tests; record result.
4. Install HyperFrames (`scripts/setup_hyperframes.py`), render one existing component; measure time per second of video.
5. Benchmark speech-to-text on one real clip: WhisperX on CPU versus Groq Whisper (speed, word-timestamp accuracy, cost).
6. Confirm the media-house render cache and proxy behaviour.
7. ~~Get the reference Shorts as files~~ done: downloaded and first-pass analyzed; transcripts and audio-event analysis still open.
8. Decide TD-02 (path dependency now, pinned commit later).

## Done so far (2026-11-28)

Working end to end on the Lautester Hammer clip (87 s raw, 37 s Short, about 2 minutes to build, QC passes):

- Project model, reversible operations, undo/redo, atomic store with operation log (tests).
- Groq Whisper transcription with word timestamps; phrase planner; voice-only cut with optional speed-up.
- Third-party fetch (footage at 1080x1920 and images) with creator, source, licence and on-screen credit.
- White-background product cutout, procedural paper texture, eight animated components plus captions on HyperFrames.
- Rule-based planner: headline, no-licence pictogram, F2 and age badges, spec lines, price sticker, payoff clip, captions with one emphasised word, brand spelling lexicon.
- Synthesized sound effects and music, speech-ducked mix, -14 LUFS with limiter.
- QC: size, codec, loudness, clipping, silence, black frames, overlaps, safe area, claims spoken, licences. It caught real defects (a +0.3 dB peak) that are now fixed and tested.
- 77 fast tests and 1 slow render test pass; ruff is clean.

Not done yet, in priority order:

1. Second target format: the Aldi list video (date card, several products with images and prices, closing question). Needs a multi-item template and real product images for Pyro-Superstars, Pyro-Kiste and Dicke Brummer XXL.
2. Language-model creative director through OpenRouter (model registry, budgets, ledger), and a benchmark.
3. PySide6 studio: preview, timeline, chat editing, version panel. Nothing exists yet.
4. MCP server and in-app Claude Code / Codex agents with sandbox and the render-inspect loop.
5. Render caching and scene-level previews; the whole Short is rebuilt every time.
6. Frame-level visual QC (text cropped, unreadable contrast); current QC checks the plan geometry, not pixels.
7. Licensed music and sound library; user music upload.
8. DaVinci Resolve export through media-house.
9. mypy cannot run here (TD-13).
10. Reference analysis: audio events and fonts of the two PyroNord Shorts, more references.

## P1 — Foundation and M1

9. Repo skeleton: `pyproject.toml`, uv, ruff, mypy strict, pytest, architecture tests, `CLAUDE.md`, `AGENTS.md`.
10. Project model, schema validation, migrations, operation log with inverses, undo/redo (`PROJECT_SCHEMA.md`).
11. Per-project storage and autosave; app SQLite.
12. Process runner, job queue with persisted state, cancel and retry.
13. Ingest: ffprobe metadata, proxy creation, content hashing.
14. Transcription adapter with word timestamps and a recorded `ran_on`.
15. Story operations: remove silence, remove mistake, with source ranges and the speech validator.
16. Caption render with word timing (reuse `caption_engine`).
17. Audio: speech cleanup, music bed with ducking, loudness (reuse media-house).
18. CLI render: 1080x1920 H.264 MP4.
19. M1 acceptance test on a real clip; reopen project and compare.

## P1 — AI foundation (in parallel)

20. Model registry file and router built on `content_intelligence`.
21. Per-project and per-task budgets, usage ledger without sensitive content.
22. `docs/AI_PROVIDER_INVENTORY.md` follow-up: check each existing key works and which models they reach.
23. Research current OpenRouter models, prices, structured-output and vision support; write `AI_MODEL_ROUTING.md` and `AI_COST_STRATEGY.md`.

## P2 — Creative and editing

24. Product knowledge store with provenance classes and conflict handling.
25. Asset recognition and shared library with duplicate detection.
26. Hook optimisation and story reorder with coherence check.
27. Edit-plan parser for natural-language briefs and timestamp plans.
28. Fireworks component catalogue: product reveal, price comparison, shot count, caliber, ranking, top list, callouts.
29. SFX and music libraries with licence records.
30. Cutout, tracked mosaic blur, greenscreen (ported from pyro-meme-factory).
31. Render graph and cache, scene previews.
32. QC engine with fireworks rules.
33. PySide6 studio: dashboard, assets, preview, scene editor, chat panel.
34. Progressive timeline.
35. Creative profile with approval flow.

## P2 — Agents and tools

36. MCP server with narrow tools (inspect project, read timeline, search assets, render preview, capture frames, run QC).
37. Evaluate `jg` versus `Grep` on the three repositories; document in `AI_TOOL_EVALUATION.md`.
38. Agent port, Claude Agent SDK adapter, sandboxed workspace, audit log.
39. Visual feedback loop for components.
40. Codex adapter after checking its supported integration.

## P3 — Later

41. Optional Resolve export workflow and compatibility test.
42. Cloud rendering and cloud generation options.
43. Vector retrieval, only after a measured need.
44. Evaluation framework and benchmark reports across representative projects.
45. YouTube upload (reuse of pyro-meme-factory publish code).
