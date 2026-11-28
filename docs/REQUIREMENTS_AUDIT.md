# Requirements audit: what was asked, what exists

Audit of the master prompt, the AI addendum, the in-app Claude Code addition and the later direction from the channel owner (MESC), against the repository on 2026-11-28 (commit `4b591c1`).

Status: **OK** done and verified, **PART** exists but incomplete or unverified, **GAP** missing.

## Direction added later (highest priority)

| Requirement | Status | Note |
|---|---|---|
| Visual identity is the owner's channel **MESC** (and the quality of the PyroStop Shorts), not PyroNord. Reuse media-house's identity: article cut-outs with glow, black grid background, its captions and motion graphics | GAP | Current look is paper texture, orange pills, yellow stickers: an invented style. media-house has `motion_graphics_engine` (scene parts: charts, creator, fx, interface, paper, process, typography; skins), `caption_engine`, and reference frames in `media-house/scratch/{mesc,pyrostop,PyroPhoenix}` |
| Far more action: many matching, smooth, dynamic cuts, more motion graphics, stock video, B-roll; PyroStop-level rhythm | GAP | Aldi 0.67 graphics/s, Hammer 0.27, one static background, no cuts between visuals, no B-roll, no transitions |
| A director that analyses the raw footage and conceives the concept (what belongs in, what not), integrated through the in-app Claude agent | GAP | Planner is regex rules; the agent can only draft one component |
| Fetch assets, memes and product videos automatically and place them correctly | PART | Product photos for 4 lexicon products; no meme or product-video or stock search and placement |
| Music from the YungBroke collection (owner states permission): a small curated set (sleepless, atmospheric, ...) | GAP | Only a synthesized bed |
| Audio and video improvement, grading | GAP | highpass and loudnorm only; no denoise, no colour grade |
| Fully autonomous, self-improving with many tries | PART | Build is automatic; no render-review-improve loop |

## Part 1: Vision

| Requirement | Status |
|---|---|
| Upload raw video and assets, optional brief, review, correct by language or editor, export | PART: CLI and studio; no brief input, no export panel |
| Video and audio analysis | PART: ffprobe, loudness, silences; no video analysis (faces, gestures, scene change, quality) although media-house has it |
| Transcription with word timestamps | OK (Groq Whisper) |
| Audio enhancement | PART |
| Remove mistakes, silences, unnecessary passages | PART: pauses and trailing thank-you only; no retake or repeat detection |
| Story restructuring, hook optimisation | GAP |
| Asset recognition and assignment, B-roll | GAP |
| Motion graphics, animated captions | PART (captions OK; graphics not on-brand) |
| VFX and compositing | GAP |
| SFX and music selection and sync, transitions | PART: synthesized SFX synced to cues, no transitions, no curated music |
| Final render, QA | OK for render; QA PART |
| Reference analysis of the **three** original Shorts, persistent document | PART: the owner's two PyroNord Shorts were analysed; the three prompt URLs (`-8qtEfSlzTs`, `Oqo93p_uCO8`, `dgzUO2B17Cw`) and the PyroStop Shorts were never analysed |

## Part 2: Architecture and deployment

| Requirement | Status |
|---|---|
| Local-first, hybrid cloud, clear local versus cloud visibility | PART: each transcript records `ran_on`; no overview |
| Repository audit with reuse table | OK (structural; tests of both apps never run) |
| Central orchestrator with dependencies, parallel jobs, retries, cancellation, recovery | GAP: `make_short` is a sequential function that skips finished steps |
| 12 logical modules | PART: no media-analysis service, asset-management service, VFX engine, render manager |
| Rendering: 1080x1920, **source-aware fps**, H.264, audio mix, layers, captions, VFX, **transitions**, overlays | PART: fixed 30 fps, no VFX, no transitions |
| DaVinci Resolve optional export | GAP (media-house has `resolve_export` and `resolve_adapter`) |
| Progressive timeline editor | GAP |
| Shared persistent asset library across projects | GAP: assets are per project |

## Part 3: Project model and versioning

| Requirement | Status |
|---|---|
| Versioned document with metadata, video settings, timeline, tracks, scenes, clips, assets, audio, music, captions, graphics, VFX, creative profile, edit plan, AI decisions, overrides, render settings, history | PART: has sources, assets, transcripts, story, history, settings; the graphics plan, captions, music, SFX are derived into `*.plan.json`, not part of the model |
| Single source of truth for UI, AI, preview, render | PART: story and settings yes, graphics no |
| Stable IDs, schema validation, migrations | PART: IDs yes, validation yes, migration mechanism with no migrations |
| Undo, redo, reversible AI edits | PART: story and settings only, grouped |
| Version history with revert, scene regeneration, backups, autosave | GAP |
| Manual overrides AI must not replace | GAP |

## Part 4: Agents and services

| Agent | Status |
|---|---|
| Footage analyst (speech, silence, mistakes, repeats, pauses, expressions, gestures, camera, quality, scene changes) | PART: speech, pauses |
| Speech and story editor (remove mistakes and repeats, move strong statements forward, hook, coherence check) | PART |
| Asset manager (recognise products, logos, packaging, labels, memes, sound; associate with scenes; shared library; manual correction) | GAP |
| Creative director (talking head, product photo or footage, graphics, diagrams, text, meme, comparison, generated illustration) | PART: rules, two formats |
| Motion-graphics director | PART |
| Sound designer | PART |
| VFX director | GAP |
| Quality controller | PART |
| Render manager (previews, caching, jobs, exports) | GAP |
| Structured operations: create scene, split clip, remove, reorder, assign asset, add graphic, modify animation, add VFX, add SFX, modify caption, change transition, render scene | PART: remove, reorder, set settings |

## Part 5: Product knowledge

| Requirement | Status |
|---|---|
| Product layer: identity, manufacturer, retailer, price, shots, duration, caliber, effects, category, performance, price-performance | PART: a lexicon of 4 products; facts only as spoken |
| Provenance classes: spoken, label, external source, AI interpretation | GAP |
| Online research with source URLs; conflicts surfaced; user can inspect and correct | GAP |

## Part 6: Motion graphics

| Requirement | Status |
|---|---|
| Configurable component system | OK (code components plus declarative templates) |
| Catalogue of about 22 types | PART: product, kicker, spec line, badge, price, pictogram, calendar, caption, cta, footage. Missing: price and product comparison, statistics, shot count, duration indicator, ranking and top lists, info cards, arrows and callouts, progress, timelines, diagrams, section and chapter transitions, end screens, emphasis animations |
| Original, consistent identity (MESC) | GAP |
| Black grid background, controlled glow, particles, depth, camera movement | GAP |
| Preview, adjust parameters, presets, duplicate, modify, reuse across projects | PART: MCP preview of drafts only; no UI, presets or duplication |

## Part 7: VFX

All GAP: mosaic and selective blur, tracked blur masks, background removal, green screen, meme overlays, glow, light effects, particles, motion effects, masking, tracking, product separation, layered compositing. (pyro-meme-factory has cutout, greenscreen and tracking; media-house has VFX engine and background removal.)

## Part 8: Audio

| Requirement | Status |
|---|---|
| Speech enhancement (noise, clipping, consistency, clarity) | PART |
| Categorised searchable SFX library (clicks, ticks, pops, whooshes, wipes, swipes, impacts, risers, builds, reveals, shines, sparkles, emphasis, ambience) | PART: 7 synthesized effects, no catalogue |
| SFX synced to entrances, text, reveals, cuts, transitions | PART |
| Music always present; curated licensed collection; user uploads; AI selection by content and pacing | GAP (synth bed only) |
| Ducking, automation, fades, loudness | OK (ducking, loudnorm, limiter) |
| Licence tracking for music and assets | PART: assets yes, music no |

## Part 9: Captions

Word timing, emphasis of numbers and key words, consistent typography, readable: OK. Controls for typography, position, animation, emphasis in the UI: GAP.

## Part 10: Asset intelligence

Recognition, categorisation, product matching, logo recognition, duplicate detection, metadata, scene association, recommendations, manual correction: GAP. Generated diagrams and illustrations clearly labelled: GAP.

## Part 11: Editor

| Requirement | Status |
|---|---|
| Dashboard, asset browser, preview, timeline, scene editor, graphics browser, VFX, audio, captions editor, chat, export, settings | PART: project list, preview, story, graphics list, chat, quality, agents |
| Progressive multitrack timeline | GAP |
| Natural-language edits | PART: 4 actions (remove, move, speed, captions) |
| Edit plans (brief and timestamp plans) | GAP |
| Show what changed, reject, refine | PART |

## Part 12: Preview and performance

Three preview tiers, proxies, render cache, dependency-aware rendering graph, scene-level rendering, cancellation, failure recovery: GAP. Only a full render and single-frame snapshots exist.

## Part 13: Creative learning

Persistent creative profile with approvals and rejections, scoped global/project/context: GAP.

## Part 14: Quality control

| Area | Status |
|---|---|
| Visual: aspect, black frames, overlaps, safe area | PART (plan geometry, not pixels); missing media, cropped text, unreadable captions, excessive effects, inconsistent typography, wrong product image, discontinuities: GAP |
| Audio: clipping, loudness, silence | PART; masked speech, sync, music interruptions, sfx overuse: GAP |
| Story: coherence, missing context, repeats, weak pacing, unsupported claims | PART: claims and pacing metric only |
| Technical: references, timestamps, render errors, incomplete files, serialisation | PART |

## Parts 15 to 19

| Item | Status |
|---|---|
| Resolve export | GAP |
| Docs for architecture, schema, decisions, AI | OK; component library docs, API docs, rendering docs, developer examples: GAP |
| MCP server with narrow tools | OK (12 tools); tools to create or modify graphics in a project and render projects: GAP |
| Phases 0 to 8 | Phase 0 OK, 1 PART, 2 PART, 3 PART, 4 PART, 5 GAP, 6 PART, 7 GAP, 8 PART |
| Tests: project, serialisation, speech editing, graphics render, mix, undo, export | OK; asset recognition, preview updates, render caching, version recovery, missing assets, failed render jobs: GAP |
| Complete example project with test footage and assets and an automated end-to-end test of all 13 steps | GAP |

## Addendum: AI architecture

| Requirement | Status |
|---|---|
| Provider inventory | OK |
| OpenRouter gateway, registry, routing, fallback, budgets, ledger, privacy | OK |
| Model benchmark on Pyro tasks | GAP |
| Prompt caching, context reduction, duplicate-request avoidance | GAP |
| `CLAUDE.md`, `AGENTS.md` | OK; `.claude/skills/` GAP |
| Motion-graphics agent workflow including adding an approved component | PART: draft, validate, preview, approve; no command to promote, no test run step |
| Jevgrep and local search tools | OK (evaluated, documented) |
| Tool evaluation by category (speech, vision, image, motion, research) | PART |
| Retrieval decision | OK (documented: SQLite FTS first) |
| Persistent creative knowledge layer with source, date, confidence; user can inspect, correct, remove | GAP |
| Evaluation system with approved and rejected decisions stored | PART: metrics yes, decision store no |
| MCP tool set including inspect component, create graphic, render preview, inspect render | PART |

## In-app Claude Code

| Requirement | Status |
|---|---|
| Agent SDK integration with API key or OpenRouter, no subscription assumption | OK (verified live) |
| Creative engineering: create components, transitions, effects, compositing, debug renders | PART: components only |
| Visual feedback loop | OK for components; not for whole Shorts |
| Persistent sessions, iterative feedback, approval before replacing existing work | GAP |
| Safe execution: sandbox, allowlist, audit, approval, rollback of versioned component changes | PART: no versioned rollback |
| Unified agent interface with capabilities (Claude, Codex, OpenRouter models) | OK (Codex unverified) |
| Agent selection in UI, Pyro AI may delegate | PART: selection in the UI; no delegation |
| Independence from agents | OK |
