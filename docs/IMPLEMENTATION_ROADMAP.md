# Implementation Roadmap

Phases follow the master prompt. Changes from the prompt: a **Phase 0b** (verification of reuse assumptions) and a **headless vertical slice (M1)** before any UI. Each phase ends with tests and an honest status report; nothing is called complete without a passing test.

Effort scale: S = days, M = 1 to 2 weeks, L = 3 to 6 weeks, XL = more than 6 weeks (one developer plus agents, rough).

| Phase | Goal | Effort | Exit test |
|---|---|---|---|
| 0 | Repository audit, architecture, decisions (this set of docs) | done | docs reviewed by the user |
| 0b | Verify reuse: run both test suites, run media-house `check.py` on a snapshot, read the 14 unread modules, confirm HyperFrames install and one real render, confirm render caching, test STT options, evaluate `jg` | S | `REPOSITORY_AUDIT.md` open items closed; measured STT speed and cost |
| 1 | Foundation: repo skeleton, tooling (uv, ruff, mypy, architecture tests), project model, operation log, undo/redo, storage, asset library, app shell | M | create, edit, save, reload, undo a project; schema migration test |
| **M1** | **Headless slice:** ingest a talking-head file, transcribe with word times, remove silences and mistakes with source ranges, add captions, mix music, render 1080x1920 MP4 from the CLI | M | one real clip rendered; every speech clip traceable to source timestamps; reopen project unchanged |
| 2 | Media ingestion and analysis: metadata, proxies, speech, audio and video analysis, scene and silence detection, asset recognition | M | analysis job survives restart, cancel and retry |
| 3 | Story intelligence: story planner, hook optimisation, edit-plan parsing (brief and timestamp plans), reversible edits, "no invented speech" validator | L | validator rejects any invented text; AI edit can be undone |
| 4 | Creative engine: fireworks component catalogue on HyperFrames, captions with emphasis, product showcase, diagrams, SFX and music library with licence records | L | each component previewed and rendered; licences recorded |
| 5 | VFX: cutout, mosaic blur with tracking, greenscreen, glow and particles, layered compositing | M | tracked blur holds on test clip |
| 6 | Editing experience: PySide6 studio, live preview, scene editor, progressive timeline, chat editing, manual overrides, version history | XL | full manual and chat edit session, no lost work |
| 7 | Production: render graph and cache, hybrid cloud, final encode, optional Resolve export | L | change one graphic, only its node re-renders |
| 8 | Quality: QC engine, end-to-end tests, long-job and recovery tests, performance | M | acceptance scenario of Part 18 passes |
| A | AI infrastructure (parallel to 1 to 4): model registry, budgets, benchmarks, evaluation framework, MCP server | L | benchmark report; budget limit stops a job |
| B | In-app agents: Agent SDK adapter, sandbox, visual feedback loop, Codex adapter | L | agent creates a component and iterates from rendered frames in a temp workspace |

## Recommended first milestone: M1 (headless vertical slice)

Reason: it forces the project model, orchestrator, transcription, speech editing, captions, audio and render to work together on real footage before any UI is built. It exposes the biggest risks early (CPU transcription speed, HyperFrames render time, speech coherence). It uses mostly reused modules, so most of the effort is the project model and the integration.

Needed from the user for M1: one real talking-head clip (30 to 90 seconds), and two or three product photos.

## Dependencies between phases

0b before 1. 1 before everything. M1 needs 1 plus slices of 2 to 4. A runs beside 1 to 4 and feeds 3. B needs 6 or the MCP server from A. 7 needs 4 and 5.
