# Reuse Strategy

Legend for **Action**: `use` = consume as is through its contract; `adapt` = needs configuration or a thin wrapper; `port` = copy into Pyro Studio and rewrite to its rules; `build` = does not exist; `replace` = existing approach does not fit.

All media-house reuse follows TD-02 (path dependency first, pinned commit later) and goes only through `application.contracts`. Quality ratings are from structure, tests present and docs. Behaviour is not verified yet (Phase 0b).

## From media-house

| Capability | Location | Dependencies | Action | Notes |
|---|---|---|---|---|
| Speech transcription, word timing | `audio_intelligence` | whisperx, torch, parselmouth | adapt | CPU only here. Compare with Groq Whisper. Needs a source-timestamp contract for every retained segment |
| Speech cleanup and loudness | `audio_improvement`, `audio_mix_engine` | FFmpeg | use | Verify ducking and loudness targets for Shorts |
| Music and SFX | `music_and_sound_design` | FFmpeg | adapt | Asset library and licence tracking are not confirmed; build the licensed library |
| Video analysis | `video_intelligence` | mediapipe, rapidocr, CLIP (optional extra) | use | Faces, OCR, scenes |
| Reframing | `reframing_intelligence` | video_intelligence | use | `shorts_talking_head` profile exists |
| Story and edit decisions | `editing_intelligence`, `story_architecture`, `pacing_intelligence` | content_intelligence | adapt | Add the "never invent speech" guarantee as a validated operation set |
| Edit plan to timeline | `edit_plan_compiler`, `timeline_builder` | — | adapt | Outputs must be mapped to the Pyro Studio project model |
| Motion graphics | `motion_graphics_engine` | HyperFrames, Node, headless Chrome | adapt | Scene-part catalog has charts, typography, fx, interface, process. Fireworks product components are new |
| VFX | `vfx_engine` | FFmpeg | adapt | Keyer, filter graph. No matting or tracking model ships; port pyro-meme-factory tracking and use rembg/BiRefNet |
| Captions | `caption_engine` | motion_graphics_engine | use | Check emphasis for numbers and prices |
| Asset catalog | `media_library`, `asset_relationships` | SQLite | adapt | Cross-project shared library needs confirmation |
| Image generation, cutouts | `visual_asset_generation` | hosted API, rembg | adapt | Must label generated versus real product images |
| Model routing | `content_intelligence` | OpenRouter, Groq, Gemini, Ollama | adapt | Add registry file, per-project budgets, benchmark harness |
| Brief, facts, claims, fact gate | `production_project` | SQLite | adapt | Matches the product-knowledge rule; extend with provenance classes |
| Spoken-claim checking | `spoken_truth` | — | adapt | Candidate for the "do not invent speech" check |
| Quality control | `quality_control`, `export_validation`, `media_pipeline` Short gate | FFmpeg, mediapipe | adapt | Add fireworks-specific rules |
| Proxies and render jobs | `proxy_manager`, `render_manager` | FFmpeg | use | Dependency-aware render graph and cache are not confirmed; verify |
| Resolve export | `resolve_adapter`, `resolve_export` | Resolve scripting | use (optional) | Needs Resolve installed |
| Style memory | `style_memory`, `style_gate`, `revision_engine` | SQLite | adapt | Must respect "learning never silently changes global rules" |
| Architecture tests, tooling | `tests/architecture`, `scripts/check.py`, ruff/mypy config | — | port | Copy the pattern, not the code |

## From pyro-meme-factory

| Capability | Location | Action | Notes |
|---|---|---|---|
| Cutout with stored mask | `library/cutout.py` | port | Compare against media-house's BiRefNet default before choosing |
| Greenscreen detection and keying | `library/greenscreen.py` | port | Small; add tests |
| Object tracking for blur masks | `library/tracking.py` | port | Basis for the tracked mosaic blur |
| Text motion measurement | `library/textmotion.py` | port (low priority) | Meme-specific |
| Compositor with same-code preview and render | `render/compose.py`, `render/export.py` | port the idea | Pyro Studio needs layered timeline compositing, not meme layers |
| OpenRouter client | `ai/client.py` | replace | media-house router covers it with cost specs and policies |
| UI components and theme | `ui/components.py`, `ui/theme.py`, `docs/DESIGN_SYSTEM.md` | port | Reference for dark-studio look; do not copy the data-bound views |
| Discovery, scoring, publishing | `discovery/`, `scoring/`, `publish/` | do not reuse now | YouTube upload may matter later |

## Build from scratch

- Pyro Studio project model, operation log, undo/redo and versioning (`PROJECT_SCHEMA.md`).
- Production orchestrator with job graph, retries, cancellation and recovery.
- Fireworks product knowledge layer with provenance classes.
- Fireworks motion-graphics components (product reveal, price compare, shot count, caliber, ranking, top list).
- Licensed music and SFX library with licence records.
- Pyro-specific creative profile, reference-analysis store and evaluation harness.
- MCP server and Claude Agent SDK integration with sandboxing.
- Fireworks-specific QC rules.

## What I would not reuse

- media-house `scratch/`, `.claude/`, `UsersL14mh_workaldi-craft/`: archives and experiments, not source.
- Any `.env` files. Pyro Studio reads credentials from its own environment configuration (see `AI_PROVIDER_INVENTORY.md`).
