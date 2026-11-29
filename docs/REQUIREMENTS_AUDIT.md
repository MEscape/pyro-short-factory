# Requirements audit: what was asked, what exists

Audit of the master prompt, the AI addendum, the in-app Claude Code addition and the direction of the channel owner (MESC), against the repository after the director rebuild (2026-11-28). Evidence is a test name, a command or a path. **OK** done, tested and run on real material; **PART** exists but is incomplete or not verified the way the row asks; **GAP** missing.

Real runs: `docs/evidence/README.md` (metrics and contact sheets per round, both recordings). Fast tests: `python -m pytest`; slow tests (real renderer): `python -m pytest -m slow`. Nothing here was heard by a person: sound is judged by measurements, and the studio window was driven by tests and screenshots, not by someone clicking through it.

## Direction added later (highest priority)

| Requirement | Status | Evidence |
|---|---|---|
| Visual identity is the owner's channel MESC, not an invented style | OK | media-house skins ported (`graphics/skins/`, `graphics/overlay.py`), new `mesc_*` skins, grid ground with diagonal bars and glow cards (`render/background.py`); frames in `docs/evidence/*/round_*/contact_sheet.jpg`, `docs/evidence/catalogue.jpg`; the independent review scores identity 9 of 10 in round 1 (`docs/evidence/aldi/round_1/review.json`). Judged by frames and a model, not by the owner. |
| Far more action, matching cuts, stock, B-roll, product footage, memes, PyroStop rhythm | OK | Aldi 0.67 graphics/s before; now 0.78 to 0.83 shot changes/s and 1.2 to 1.5 visual events/s, longest still 1.6 s, 6 to 8 transition kinds, 24 to 30 % footage (`docs/evidence/README.md`); Hammer 0.27 graphics/s and a 8.6 s still before, now 0.74 to 0.81 shot changes/s. Memes: found by search with an open licence (a CC BY clip was fetched and approved live), standard-licence clips only as a credited, flagged fallback (`assets/providers.py::youtube_credited`); no curated meme set. |
| Reference analysis of the brief's three Shorts, PyroStop and MESC, with measurable targets | OK | `docs/REFERENCE_ANALYSIS.md` (14 Shorts, cut rates, technique inventory, targets); targets checked by `quality/rhythm.py` (`tests/test_director.py::test_rhythm_metrics_from_a_record`) |
| Director that analyses the raw footage and conceives the concept, through Claude | OK | `director/llm.py` (Claude Sonnet via OpenRouter, frames of the recording, `project_footage`, owner preferences, `avoid` list), `director/plan.py` (validated plan), `director/analyse.py`; tests `test_llm_answer_is_repaired_not_trusted`, `test_footage_analysis_measures...` |
| Render-review-improve loop with an independent vision model, several rounds, metrics kept | OK | `director/loop.py`, `director/review.py`; `docs/evidence/<clip>/round_N/{metrics,review,plan}.json` |
| Fetch and place product videos, stock video, memes, retailer logos, flyers with source, creator, licence, on-screen credit | PART | Logos (Wikimedia, public-domain text logos), stock and memes (Wikimedia, archive.org, YouTube CC BY, credited fallback for others, Pexels and Pixabay when keyed), product footage through supplied `payoff` assets with credit and its own sound, vision vetting, green-screen and bar clean-up (`assets/providers.py`, `stock.py`, `recognise.py`, `director/resolve.py`); credit pill `mesc_credit`. No automatic flyer search: flyers are supplied by the owner (asset id). Pexels and Pixabay are untested without keys. |
| Music from YungBrooke: curated set, catalogue, BPM, loops, duck, cut to beat, user music, synth only as fallback | OK | 17 tracks downloaded with yt-dlp, analysed (`audio/music_library.py`, catalogue in `library/assets/music/catalogue.json`, git-ignored), pick by mood and pace, bed with fades, ducking in `audio/mix.py`, cuts aligned to beats (`director/repair.py::align_to_beats`), `add_user_track`; tests `test_music_analysis_finds_tempo_and_picks_by_mood`. Loop points are start points only (no seamless loops); the tracks were not listened to. |
| Speech enhancement, SFX library, grading, stabilisation, face-aware reframing | OK | `render/cut.py::SPEECH_CHAIN` (measured on the Aldi recording: noise floor -57.5 dB already, so only -1.8 dB; `docs/evidence/audio_measure_aldi.json`), 23 effects in 14 categories (`audio/sfx_library.py`, `tests/test_director.py::test_sfx_catalogue_rotates_variants`), grading in `render/shots.py`, `deshake` option, OpenCV face crop (`render/face.py`). SFX are synthesized, not recorded. |
| Autonomous, self-improving, many tries | OK | rounds 1 to 3 per clip with the review as the critic; the E2E test runs without a person |

## Part 1: Vision

| Requirement | Status | Evidence |
|---|---|---|
| Upload raw video and assets, optional brief, review, correct by language or editor, export | OK | `cli direct --brief`, studio panels, `director/edit_plan.py`, `creative/plan_actions.py`, FCPXML export; `tests/test_end_to_end.py` |
| Video and audio analysis | OK | `director/analyse.py` (format, loudness, silences, gesture peaks, face, pace, fillers, retakes) |
| Transcription with word timestamps | OK | Groq Whisper (`speech/groq_stt.py`) |
| Audio enhancement | OK | see above |
| Remove mistakes, silences, retakes | OK | pauses and outro as before, retakes and fillers suggested as operations (`analyse.suggest_story_ops`); not applied without a decision |
| Story restructuring, hook optimisation | OK | rule suggestions (`analyse.suggest_story_ops`) and a model proposal (`chat_edit.suggest_restructure`: strongest statement first, retakes removed; one undo step; stub-tested, the real model proposal was not run on a recording) |
| Asset recognition, assignment, B-roll | OK | `assets/recognise.py`, `assets/library.py`, `director/resolve.py` |
| Motion graphics, animated captions | OK | catalogue of 39 entries, `mesc_caption` |
| VFX and compositing | OK | `render/vfx.py` (tracked blur, mosaic, background removal, green screen, glow, grain, light leak); layered compositing through the overlay; `tests/test_vfx.py`. Background removal (rembg) has no automated test because its model downloads on first use. |
| SFX, music selection and sync, transitions | OK | 16 transition kinds (`render/assemble.py`), sfx at transitions and entrances, music pick |
| Final render, QA | OK | `director/execute.py`, `quality/rhythm.py`, `quality/pixel_qc.py` |
| Reference analysis | OK | see above |

## Part 2: Architecture and deployment

| Requirement | Status | Evidence |
|---|---|---|
| Local-first, hybrid cloud, clear local versus cloud visibility | OK | `visibility.py::where_it_ran`, `tests/test_resilience.py` |
| Repository audit with reuse table | OK | `docs/REPOSITORY_AUDIT.md`, `docs/REUSE_STRATEGY.md` (tests of the two other apps were not run) |
| Central orchestrator: dependencies, parallel jobs, retries, cancellation, recovery | OK | `orchestrator.py`, `tests/test_orchestrator.py`, used by `director/execute.py` |
| 12 logical modules | OK | media analysis `director/analyse.py`, asset management `assets/`, VFX `render/vfx.py`, render manager `orchestrator.py` + `director/execute.py` + `director/scene.py` (mapping in `docs/ARCHITECTURE.md`) |
| Rendering: 1080x1920, source-aware fps, H.264, audio mix, layers, captions, VFX, transitions, overlays | OK | `director/pipeline.py::source_fps`, `tests/test_director.py::test_frame_rate_follows_the_recording`, `docs/RENDERING.md` |
| DaVinci Resolve export | PART | FCPXML 1.9 with clips, graphics lane, sound lane, markers, validated for files and durations (`resolve_export.py`); Resolve is installed on this machine but the file was not imported into a running Resolve |
| Progressive timeline editor | OK | timeline widget with picture, graphics, captions, sound and music tracks; click selects a scene; dragging a cut is the `MoveCut` operation (`test_timeline_cut_drag_vfx_settings_and_learning`). No trimming of graphic durations by dragging (use the scene editor). |
| Shared persistent asset library across projects | OK | `assets/library.py` (SQLite FTS5, duplicates by hash and perceptual hash, manual correction wins) |

## Part 3: Project model and versioning

| Requirement | Status | Evidence |
|---|---|---|
| Versioned document with all listed parts | OK | schema v2: director plan (scenes, graphics, SFX, VFX, transitions), captions config, music, render settings, AI decisions, history (`project/models.py`, `docs/PROJECT_SCHEMA.md`). Timeline, tracks and clips are projections of the plan. |
| Single source of truth for UI, AI, preview, render | OK | the plan; every consumer reads it |
| Stable IDs, schema validation, migrations | OK | `project/store.py::_v1_to_v2`, `tests/test_plan_ops.py::test_v1_documents_migrate_to_v2` |
| Undo, redo, reversible AI edits | OK | every operation has an inverse, grouped (`test_every_plan_operation_is_reversible`) |
| Version history with revert, backups, autosave, scene regeneration | OK | `project/versions.py` (`test_versions_revert_backup_and_autosave`); scene regeneration is `SetShot` with a regenerated shot |
| Manual overrides AI must not replace | OK | `operations.manual_overrides`, `OverrideLockedError` (`test_ai_cannot_override_a_manual_choice`) |

## Part 4: Agents and services

| Agent | Status | Evidence |
|---|---|---|
| Footage analyst | OK | `director/analyse.py` |
| Speech and story editor | OK | fillers, retakes, hook, dependent openings (`director/analyse.py`), model coherence check (`director/coherence.py`, stub-tested), reversible operations |
| Asset manager | OK | library, recognition, manual correction, duplicate detection |
| Creative director | OK | `director/llm.py`, `director/rules.py` |
| Motion-graphics director | OK | catalogue skins chosen by the director; agents can draft template components |
| Sound designer | OK | `_sfx_events`, music pick, ducking |
| VFX director | OK | the language-model director may add up to two effects per shot (glow, light leak, grain, tracked blur or mosaic) in its answer; validated in `llm.build_plan` (`test_director_effects_are_validated`). It has not yet chosen a blur on a real recording because the two supplied clips contain nothing to hide. |
| Quality controller | OK | `quality/rhythm.py`, `quality/pixel_qc.py`, review |
| Render manager | OK | orchestrator, caches, scene and tier previews |
| Structured operations (create scene, split, remove, reorder, assign asset, add graphic, modify animation, add VFX, add SFX, modify caption, change transition, render scene) | OK | `project/plan_ops.py`, `director/scene.py::render_scene` |

## Part 5: Product knowledge

| Requirement | Status | Evidence |
|---|---|---|
| Product layer with fields | OK | `knowledge.py` (price, shots, caliber, duration, NEM, category, effect, retailer, manufacturer, performance) |
| Provenance classes spoken, label, external, AI | OK | `Knowledge.add`; AI facts never shown without a choice (`showable`); `tests/test_knowledge_learning.py`. Label reading from packaging pictures: `read_label` (vision route, only printed text, stored with provenance `label`); tested with a stub router, not run on real packaging. |
| Online research with source URLs, conflicts surfaced, user can inspect and correct | OK | `research()` keeps only facts whose quote is on the page; `conflicts`, `choose`, `remove` |

## Part 6: Motion graphics

| Requirement | Status | Evidence |
|---|---|---|
| Configurable component system | OK | skins plus template components |
| Catalogue (price and product comparison, statistics, shot count, caliber, duration, effect description, ranking and top lists, info cards, arrows and callouts, progress, timelines, diagrams, section transitions, end screens, emphasis) | OK | `graphics/catalogue.py`, `docs/COMPONENTS.md`, `docs/evidence/catalogue.jpg` (39 entries rendered) |
| Original consistent identity (MESC) | OK | see direction |
| Grid ground, glow, particles, depth, camera movement | OK | `render/background.py`, fx skins, camera moves in `render/shots.py` |
| Preview, adjust parameters, presets, duplicate, reuse across projects | OK | `catalogue.save_preset`, `duplicate`, studio Graphics browser and scene editor (`test_scene_editor_timeline_captions_and_versions...`). Parameter editing in the studio is by add and modify operations, not a form per skin. |

## Part 7: VFX

OK for mosaic and selective blur with OpenCV tracking, background removal (rembg), green screen, glow, light effects, particles (fx skins), masking by box, layered compositing, product separation (cut-outs on the grid): `render/vfx.py`, `tests/test_vfx.py`. PART: motion effects beyond camera moves, motion tracking of graphics to objects (labels that follow an object) are not done.

## Part 8: Audio

| Requirement | Status | Evidence |
|---|---|---|
| Speech enhancement | OK | measured, see above |
| Categorised searchable SFX library | OK | 23 effects, 14 categories (`audio/sfx_library.py`) |
| SFX synced to entrances, text, reveals, cuts, transitions | OK | `director/execute.py::_sfx_events`, QC `sfx_sync` |
| Music always present, curated, user uploads, AI selection by content and pacing | OK | see direction |
| Ducking, automation, fades, loudness | OK | `audio/mix.py`; measured -14 LUFS in every round |
| Licence tracking for music and assets | OK | track and asset records with source, creator, licence |

## Part 9 and 10: Captions and asset intelligence

Captions: OK, `mesc_caption` (word timing, emphasis of numbers and key words), controls (position, size, words per caption, colour) in the studio Captions tab (`SetCaptions` operation). Asset intelligence: OK for recognition, categorisation, duplicate detection, metadata, scene association and manual correction; product matching and logo recognition are by name from the speech and the lexicon, not by looking at the picture; generated diagrams are labelled "Grafik: erzeugt" (`GENERATED_SKINS`).

## Part 11: Editor

| Requirement | Status | Evidence |
|---|---|---|
| Dashboard, asset browser, preview, timeline, scene editor, graphics browser, VFX, audio, captions editor, chat, export, settings | OK | tabs Story, Graphics, Chat, Quality, Agents, Timeline (scene editor with effects), Graphics browser, Assets, Audio, Captions, Settings, Learning, Export (`studio/panels.py`); driven by tests offscreen, not by a person |
| Progressive multitrack timeline | OK | see Part 2 |
| Natural-language edits for all operations | OK | `creative/plan_actions.py` (13 action types) in `chat_edit` |
| Edit plans (brief and timestamp) | OK | `director/edit_plan.py` (`test_timestamp_plan_becomes_reversible_operations`, `brief_constraints`, `apply_constraints`) |
| Show what changed, reject, refine | OK | operation log, undo, reasons per operation |

## Part 12: Preview and performance

OK: three tiers (stills, proxy, final) plus scene-level rendering (`director/scene.py`), per-shot render cache, job graph with cancellation and failure recovery, source proxies (`source_proxy`); the previews are buttons in the studio Export tab and a tool of the server. The proxy tier is derived from a final render.

## Part 13: Creative learning

OK: `creative/learning.py`, scopes global, project, context; observations stay pending until the owner approves; the director reads approved entries (`tests/test_knowledge_learning.py::test_learning_needs_approval_before_it_is_used`). The studio Learning tab lists, approves, rejects and deletes entries.

## Part 14: Quality control

| Area | Status | Evidence |
|---|---|---|
| Visual: aspect, black frames, cropped text, contrast, missing media, excessive effects, inconsistent typography, discontinuities | OK | `quality/pixel_qc.py` (decoded frames, alpha of the graphics layer, plan record); wrong product image is checked only through the vision review |
| Audio: clipping, loudness, silence, masked speech, sync, music interruptions, sfx overuse | OK | `speech_masking_db`, `music_gaps`, `plan_findings`; limiter and loudness in the mix |
| Story: coherence, missing context, repeats, pacing, unsupported claims | OK | repeats, dependent openings, pacing, fact check, model coherence check (`director/coherence.py`) |
| Technical: references, timestamps, render errors, incomplete files, serialisation | OK | jobs report, `validate_fcpxml`, schema validation |

## Parts 15 to 19

| Item | Status | Evidence |
|---|---|---|
| Resolve export | PART | see Part 2 |
| Docs: architecture, schema, decisions, AI, components, API, rendering, examples | OK | `docs/ARCHITECTURE.md`, `PROJECT_SCHEMA.md`, `TECHNICAL_DECISIONS.md`, `DIRECTOR.md`, `RENDERING.md`, `COMPONENTS.md`, `API.md` |
| MCP server with narrow tools | OK | 16 tools: the original 12 plus `read_director_plan`, `plan_edit`, `graphics_catalogue`, `render_scene_preview` (renders one scene and returns a frame; `tests/test_end_to_end.py::test_an_agent_can_render_one_scene_and_look_at_it`) |
| Phases 0 to 8 | PART | per-phase table below: all exit tests have a test or a real run except 0b (the test suites of media-house and pyro-meme-factory were never run) and 6 (no person has used the studio) |
| Tests: project, serialisation, speech editing, graphics render, mix, undo, export, asset recognition, preview updates, render caching, version recovery, missing assets, failed render jobs | OK | `tests/test_director.py` (caching), `test_orchestrator.py` (failed jobs, recovery), `test_resilience.py` (missing assets), `test_plan_ops.py` (versions), `test_catalogue.py`, `test_vfx.py`; preview updates are covered by the studio window test |
| Complete example with generated footage and assets and an automated end-to-end test of the 13 steps | OK | `tests/test_end_to_end.py` (slow, passes) |

### Roadmap phases against their exit tests (`docs/IMPLEMENTATION_ROADMAP.md`)

| Phase | Status | Evidence |
|---|---|---|
| 0 Audit and decisions | OK | docs |
| 0b Verify reuse | PART | HyperFrames install and real renders, render caching, speech engine choice verified; the two other apps' test suites were not run |
| 1 Foundation | OK | project model, operation log, undo, storage, library, migration test |
| M1 Headless slice | OK | `direct` and `make` on both recordings |
| 2 Ingestion and analysis | OK | `director/analyse.py`, orchestrator persists state across restarts (`test_recovery_skips_finished_jobs_and_reruns_interrupted`) |
| 3 Story intelligence | OK | validator, edit plans, hook and retake suggestions, coherence check |
| 4 Creative engine | OK | catalogue, captions, SFX and music with licence records |
| 5 VFX | OK | tracked blur holds on a test clip (`tests/test_vfx.py`) |
| 6 Editing experience | PART | studio tabs and operations tested offscreen; no person has used it |
| 7 Production | PART | render graph, cache and recovery done; changing one graphic re-renders the whole graphics layer (one node), not only that graphic; Resolve export validated, not imported |
| 8 Quality | OK | `tests/test_end_to_end.py`, QC engines, recovery tests |
| A AI infrastructure | OK | registry, budgets (the ledger stops a job), benchmark, cache, MCP server |
| B In-app agents | OK | Claude agent verified live earlier, Codex ran live once, sessions, sandbox, rollback |

## Addendum: AI architecture

| Requirement | Status | Evidence |
|---|---|---|
| Provider inventory, OpenRouter gateway, registry, routing, fallback, budgets, ledger, privacy | OK | `docs/AI_PROVIDER_INVENTORY.md`, `ai/` |
| Model benchmark on Pyro tasks | PART | `docs/AI_BENCHMARK.md`: six cases on six routes, run twice (`docs/AI_MODEL_ROUTING.md` shows the variance: one run per case is a smoke test, not a ranking); `creative_direction` has no case |
| Prompt caching, context reduction, duplicate-request avoidance | OK | `ai/cache.py`, `tests/test_ai_cache.py` (provider-side prompt caching is not used) |
| `CLAUDE.md`, `AGENTS.md`, `.claude/skills/` | OK | five repo skills |
| Motion-graphics agent workflow including adding an approved component | OK | draft, validate, preview, approve, replace with approval, rollback (`agents/sessions.py::ComponentLibrary`). Agents author template components, not skins (JavaScript). |
| Tool evaluation by category | PART | `docs/AI_TOOL_EVALUATION.md` as before |
| Persistent creative knowledge layer with source, date, confidence; user can inspect, correct, remove | OK | `knowledge.py` |
| Evaluation system with approved and rejected decisions stored | OK | metrics per round, `creative/learning.py`, `AiDecision` in the project |
| MCP tool set including inspect component, create graphic, render preview, inspect render | OK | `plan_edit` with `add_graphic`, `render_scene_preview`, `read_director_plan`, `run_qc`, `snapshot` |

## In-app Claude Code

| Requirement | Status | Evidence |
|---|---|---|
| Agent SDK integration with API key or OpenRouter, no subscription assumption | OK | verified live earlier, `agents/claude_agent.py` |
| Creative engineering: components, transitions, effects, compositing, debug renders | PART | agents author template components and, through `plan_edit`, add graphics, effects and transitions of the catalogue; they cannot write new skins (JavaScript) or filters, by design |
| Visual feedback loop | OK | components with snapshots; whole Shorts through the director loop |
| Persistent sessions, iterative feedback, approval before replacing | OK | `agents/sessions.py`, studio agent tab, `tests/test_agent_sessions.py` |
| Safe execution: sandbox, allowlist, audit, approval, rollback of versioned changes | OK | sandbox as before, `ComponentLibrary` versions and `rollback` |
| Unified agent interface, selection in UI, Pyro AI may delegate | OK | `agents/sessions.py::delegate` with a stated reason; the Codex adapter ran live once on a simple question (`scripts_dev/codex_live.py`, which found and fixed the Windows `.cmd` path bug); creating a component with Codex was not tried |
| Independence from agents | OK | the director also runs without any agent (`--no-llm`) |
