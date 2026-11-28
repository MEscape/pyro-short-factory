# Architecture (proposal)

Status: proposal from Phase 0. It follows TD-01 to TD-11 in `TECHNICAL_DECISIONS.md`. Nothing here is implemented yet.

## 1. Shape

A local-first **modular monolith** in Python 3.13 with a PySide6 desktop shell, using media-house's hexagonal rules: each module has `domain / application / infrastructure / presentation`, modules talk only through `application.contracts`, a composition root wires adapters, and architecture tests enforce the dependency rule.

```
pyro_studio/
  bootstrap/              composition root, CLI, config
  core/                   process runner, job queue, event bus, paths
  modules/
    project_model/        versioned project document, operations, undo/redo, history
    orchestrator/         job graph, scheduling, retries, cancellation, recovery
    ingest/               upload, ffprobe, proxies (wraps media-house inspection/proxy)
    analysis/             speech, footage and asset analysis (wraps media-house intelligence)
    story/                story plan, speech edits with source timestamps, hook
    product_knowledge/    fireworks products, provenance classes, research, conflicts
    asset_library/        shared cross-project library, recognition, duplicates
    creative/             creative director, motion-graphics director, creative profile
    graphics/             Pyro component catalogue on HyperFrames
    vfx/                  masks, blur, tracking, cutout, greenscreen
    audio/                enhancement, SFX library, music, ducking, loudness
    captions/             word-level animated captions
    render/               render graph, cache, preview tiers, final export
    quality/              QC checks and report
    ai_gateway/           model registry, router, budgets, usage ledger
    agents/               Pyro AI, Claude Agent SDK and Codex adapters, sandbox
    mcp_server/           narrow MCP tools for inspection and edits
    exchange/             optional DaVinci Resolve export (wraps media-house)
    studio_ui/            PySide6 views
```

Media-house modules are consumed through their contracts (TD-02). Where Pyro Studio needs different behaviour it wraps the contract rather than editing media-house.

## 2. Source of truth: the project document

One versioned JSON document per Short (`PROJECT_SCHEMA.md`). The UI, AI agents, preview and renderer all read it. Every change is an **operation** (typed, validated, reversible) appended to an operation log. Current state = base snapshot + replayed operations. FFmpeg command lines and HyperFrames HTML are **derived**, never stored as truth.

## 3. Orchestrator

A job graph with typed inputs and outputs. Independent analysis jobs (audio, visual, asset indexing) run in parallel through the existing process runner and a bounded worker pool. Story planning depends on transcript plus analysis; asset assignment depends on the story and recognized assets; render requires a valid project (validated before queueing). Every job has an ID, state (`queued / running / succeeded / failed / cancelled`), a content-addressed cache key, retry policy and a record of where it ran (`local` or the service name). State is persisted in SQLite so jobs survive a restart.

## 4. Agents and AI

Not one big agent. Small services with structured output, each returning schema-validated operations:

| Service | Input | Output |
|---|---|---|
| Footage analyst | media, analysis | speech segments, silences, mistakes, repeats |
| Story editor | transcript with word times | remove / reorder / hook operations, each with source timestamps and a reason |
| Asset manager | asset files | recognized type, product link, confidence |
| Creative director | story plan, assets | per-scene visual choice |
| Motion-graphics director | scene, facts | component and parameters |
| Sound designer, VFX director | timeline | SFX, music, effect operations |
| Quality controller | project, render | findings |

**Hard rule enforced in code:** a story operation may only reference existing transcript word ranges. The validator rejects any speech clip without a source range, and any text not found in the transcript. If a reorder cannot be validated, the original order stays.

Model routing, budgets and the usage ledger live in `ai_gateway`, built on media-house `content_intelligence` (TD-06). Deterministic code does everything that does not need a model.

## 5. Rendering

Three tiers, all driven from the same project document:

1. **Instant preview:** proxy video plus a lightweight layer compositor in the UI (follows pyro-meme-factory's "same code previews and renders" idea).
2. **Scene preview:** a scene rendered by FFmpeg plus HyperFrames at reduced quality, cached.
3. **Final:** 1080 x 1920 H.264 MP4, source-aware frame rate, FFmpeg assembly and audio mix.

A **render graph** keys each artifact by a hash of the inputs that affect it (clip range, graphic parameters, component version, proxy settings). Changing one graphic invalidates only that node and the final mux. *Unverified:* whether media-house `render_manager` already provides this; Phase 0b confirms.

## 6. In-app Claude Code and Codex

An `AgentPort` exposes each agent's real capabilities (inspect, edit project, develop graphics, run code). Adapters: Pyro AI (native), Claude Agent SDK (TD-07), Codex (supported integration, checked at implementation time), OpenRouter models.

Safe execution:

- Agents work in a **temporary workspace** (a git worktree of the component library), never in the app tree.
- Permission tiers: read-only project tools; project-edit operations (validated); component development (workspace only); shell and network (off by default, explicit approval, allowlist, timeout).
- `can_use_tool` callback denies paths outside the workspace, `.env`, credentials and other projects; every call is audit-logged.
- API keys are never placed in the agent's environment; the agent calls Pyro Studio tools, and Pyro Studio holds the credentials.
- A component change is a versioned commit in the workspace; approval merges it into the library, rejection discards it.

**Visual feedback loop:** MCP tools `render_component_preview`, `capture_frames(timestamps)` and `inspect_render` return PNG frames the agent can look at, then it edits and re-renders. The app works fully without any agent installed.

## 7. Storage

- Per-project folder: `project.json` (snapshot), `ops.jsonl` (operation log), `renders/`, `cache/`, original media referenced by path or copied by choice, never modified.
- App-level SQLite: asset library, product knowledge, creative profile, usage ledger, job state, with FTS5 for search (TD-08).
- Backups: autosave of the snapshot every N operations plus version tags.

## 8. Major risks

| Risk | Impact | Mitigation |
|---|---|---|
| Reusing media-house from a dirty working tree | breakage when it changes | pin a commit (TD-02) |
| CPU-only local AI | slow transcription, cutout | cloud STT by choice, proxies, caching, background jobs |
| HyperFrames dependency (Node, Chrome, GSAP licence) | render failures, licence | `setup_hyperframes.py --check`, verify licence before shipping |
| Speech reordering produces incoherent edits | bad Shorts | validator, coherence check by an independent model, keep original order on doubt |
| Over-large scope | no working pipeline | milestone M1 is a headless vertical slice (see roadmap) |
| Reference Shorts not analyzed | style guess | collect downloadable files (`REFERENCE_ANALYSIS.md`) |
| Claude Agent SDK auth and cost | unusable or expensive | API key or cloud provider only, budget cap, optional feature |
| Windows Smart App Control blocking native libs | analysis fails | graceful degradation, already present in media-house |

## Director architecture (added 2026-11-28)

See `docs/DIRECTOR.md` (flow and plan), `docs/RENDERING.md` (render graph, caches, tiers), `docs/COMPONENTS.md` (graphics catalogue), `docs/API.md` (examples). New packages: `director/` (plan, rules, llm, repair, execute, resolve, scene, edit_plan, review, loop), `render/` (shots, assemble, background, face, vfx, proxy helpers), `graphics/` (overlay, catalogue, skins), `assets/` (library, providers, stock, recognise), `audio/` (music_library, sfx_library), `quality/` (rhythm, pixel_qc), `orchestrator.py`, `knowledge.py`, `resolve_export.py`, `creative/` (plan_actions, learning), `agents/sessions.py`, `studio/` (plan_model, panels).
