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

## Status (2026-11-28, after the director rebuild)

Working and verified on the two supplied recordings (`direct` takes a raw clip to a directed, QC-checked Short; three rounds each with an independent vision review; numbers and contact sheets in `docs/evidence/README.md`):

- MESC identity through ported media-house skins and a grid ground; one transparent graphics layer; 39 catalogue graphics; MESC captions.
- A Claude director (Sonnet via OpenRouter) writes a validated `DirectorPlan`; the rules director is the free fallback; repairs enforce the rhythm targets; the plan is data, edited by reversible operations, chat, timestamp plans, the studio and agents.
- Stock footage, logos and product footage fetched with licence records and vetted by a vision model; shared SQLite asset library; 17 YungBrooke tracks catalogued, picked by mood and pace, cuts aligned to beats, speech ducks the music.
- Speech enhancement chain, 23 synthesized effects in 14 categories placed at cuts and entrances, grading, optional stabilisation, face-aware reframing, source-aware frame rate.
- VFX: tracked blur and mosaic, background removal, green screen, glow, grain, light leak.
- Orchestrator (parallel jobs, retries, cancel, recovery), render cache, scene and tier previews, version history, backups, autosave, manual overrides.
- Product knowledge with provenance, creative learning with approval, pixel-level QC, model benchmark, answer cache, agent sessions with approval and rollback, FCPXML export for Resolve, studio panels, five repo skills, docs and a 13-step end-to-end test.

Still weak or not done, in priority order:

1. **Nobody has listened to or watched the result.** Sound is judged by measurements; the look by frames and a vision model. The owner's eye is the real test; the director's taste (shot length, B-roll choice) will need his corrections, which the learning profile can keep.
2. **B-roll relevance depends on what is free.** Without a Pexels or Pixabay key the stock comes from Wikimedia, archive.org and YouTube CC BY; fireworks are covered, other topics (money, shops) are thin and sometimes rejected by the vision check. A Pexels key would change this most.
3. **Memes** are only CC clips found by search or URLs the owner supplies; no curated meme set; no flyer search.
4. **Graphics layer render time** (about 1.5 to 3 minutes per Short, headless Chrome without GPU) is the slowest step; the proxy tier is derived from a final render.
5. **Studio:** timeline has no drag editing, VFX has no panel, preview tiers are not buttons, no settings tab, the creative profile has no UI; the window was tested offscreen, not clicked through by a person.
6. **Resolve:** the FCPXML was validated but not imported into a running Resolve.
7. **Director:** it does not choose VFX on its own; no model-written story restructure; the benchmark has five cases and no ground truth for story quality.
8. **Label reading** (product facts from packaging pictures) has no extractor; product and logo recognition is by name.
9. mypy cannot run on this machine (TD-13); the first commit `3d8b09b` mislabels the first code drop.
10. Agents author template components, not skins; the Codex adapter is unverified live; MCP tools to modify graphics and render projects are missing (the operations exist in Python).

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
