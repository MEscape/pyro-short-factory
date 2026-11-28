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

## Status (2026-11-28, end of the autonomous run)

Working and verified on the two supplied recordings (`make` takes a raw clip to a finished, QC-checked Short in 1.5 to 2.5 minutes):

- Project model, reversible operations with grouped undo, build settings as operations, atomic store and operation log.
- Speech recognition (Groq), phrase planner, voice-only cut with optional speed-up, product-name lexicon with sources.
- Two formats: single product with a credited payoff clip, and an offer list (date card, ranked products with real images and prices, closing question). Spoken-word captions, synthesized music and effects, speech-ducked mix at -14 LUFS with limiter.
- Third-party footage and images fetched by URL with creator, source, licence and on-screen credit.
- QC, metrics (`evaluate`), independent model review, model registry/router/budget/ledger on OpenRouter.
- Plain-language editing (`chat`) that becomes validated, reversible operations.
- MCP server (12 tools) with visual feedback; template components that agents can create safely; sandbox, audit log and approval; Claude Agent SDK adapter verified live; Codex adapter built but unverified.
- PySide6 studio window (model tested without Qt, window tested offscreen, playback probed on the real platform).
- 222 fast tests, 2 slow render tests, ruff clean.

Not done, in priority order:

1. **Studio gaps:** the window exists (projects, video preview that decodes and plays, story edit with undo/redo, graphics list, chat, quality metrics, agent tab with approval) but has no timeline, no scene-level editing of graphics parameters, and no frame-accurate scrubbing of the plan. Only checked on Windows through screenshots and a playback probe, not by a person clicking through it.
2. Hammer Short pacing: 0.27 graphics per second, longest still 8.6 s. Needs more beats in the explanation.
3. Render caching and scene-level previews; every build renders the whole Short.
4. Frame-level visual QC (cropped text, contrast).
5. Model benchmark across route candidates; labelled story-quality ground truth.
6. Creative profile learning with approval; UI for stored knowledge.
7. Licensed music library and user music upload; sound is judged by numbers, not by ear.
8. Tracked blur, green screen and other VFX from the plan; DaVinci Resolve export through media-house.
9. A command to promote an agent draft into the library; Codex live check.
10. mypy cannot run on this machine (TD-13); the first commit `3d8b09b` mislabels the first code drop.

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
