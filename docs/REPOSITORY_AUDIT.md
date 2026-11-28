# Repository Audit (Phase 0)

Date: 2026-11-28. Scope: `media-house` and `pyro-meme-factory`, both read-only. Nothing in either directory was modified.

**Audit depth.** This is a structural audit: directory layout, documentation, dependency manifests, module docstrings, file and line counts, and targeted reads of key files. It is **not** a line-by-line review. No test suite of either app was run yet, so "quality" statements below are based on structure, tests present and the apps' own docs, not on observed behaviour. Items marked *unverified* need a Phase 0b check.

## 1. Headline findings

1. **Both apps are Python 3.13 + PySide6 desktop applications.** Neither is a web app. The master prompt's assumptions (React frontend, Remotion) do not match the existing code. See `TECHNICAL_DECISIONS.md` TD-01.
2. **media-house is far larger than its README says.** README claims "architectural foundation only", but `src/media_house/modules/` holds 45 modules, about 275k lines of Python, and 480 test files. The README is stale.
3. **media-house already contains most of Pyro Studio's engine layers**: motion graphics (HyperFrames), VFX, captions, edit-plan compiler, audio and video intelligence, music and sound design, quality control, proxy manager, DaVinci Resolve adapter and export, an OpenRouter/Groq/Gemini model router with cost specs and a zero-retention policy, and a production project/brief/claims/fact-gate flow. Its `docs/shorts-engine/` documents a real Pyroteam Short produced and evaluated end to end.
4. **pyro-meme-factory is small (about 21k lines) and focused**: meme discovery, cutout/greenscreen/tracking, a 9:16 compositor with live preview, YouTube publishing, a polished PySide6 UI. It had a git repository with a GitHub remote but no commits; it now has 20 grouped conventional commits (2026-11-28). It keeps a live SQLite DB plus 164 MB of library media, both git-ignored.
5. **Hardware limits local AI.** This machine has 31 GB RAM and an AMD integrated GPU (no NVIDIA, no CUDA). Local WhisperX and rembg run on CPU. See the risk list in `ARCHITECTURE.md`.

## 2. Environment

| Item | Status |
|---|---|
| Python | 3.13.15 |
| uv | 0.13.0 |
| Node / npm | 24.21.0 / 11.19.0 |
| FFmpeg / ffprobe | 9.0.2 (gyan.dev full build) |
| git | 2.55.0 |
| Claude Code / Codex CLI | 2.1.292 / 0.164.0 |
| `jg` (jevgrep) | 0.8.0 installed |
| rg, fd, ast-grep, semgrep, yt-dlp | not installed |
| GPU | AMD Radeon integrated graphics, no `nvidia-smi` |
| RAM | 31 GB |

## 3. media-house

**Location:** `../media-house`. Git repo, 200 commits, 625 uncommitted changed paths (many are docs and `scratch/`). Licence `LicenseRef-Proprietary`. Directory is about 5.3 GB, mostly `.claude/` (2.8 GB) and `scratch/` (2.0 GB), not source.

**Stack:** Python >= 3.13, uv, hatchling, PySide6-Essentials 6.8, pydantic 2.9 (external data only), stdlib `sqlite3` behind repository ports, numpy, scipy, pillow, rembg[cpu], whisperx 3.8, torch 2.8, parselmouth. Optional `vision` extra: mediapipe, rapidocr, torchvision, transformers. Node is needed only for the pinned HyperFrames renderer (`scripts/setup_hyperframes.py`).

**Architecture:** modular monolith, hexagonal (domain / application / infrastructure / presentation per module), dependency rule enforced by architecture tests (`tests/architecture`). Modules talk only through `application.contracts`. Strict typing (`mypy --strict`), ruff with security rules, absolute imports only. ADRs 0001 to 0010 in `docs/adr`. `CLAUDE.md` and `AGENTS.md` already exist.

**Process model:** FFmpeg runs through a `ProcessRunner` port (`SubprocessRunner`). Config layers: defaults, settings.toml, `MEDIA_HOUSE_*` environment variables, CLI flags. Secrets only as `MEDIA_HOUSE_SECRET_*` environment variables.

### 3.1 Modules relevant to Pyro Studio

Lines are Python only, counted from `src/media_house/modules/<name>`.

| Module | LoC | Purpose (from its module docstring and layout) | Pyro Studio use |
|---|---|---|---|
| `production_project` | 15.8k | Production project owning `production_project.db`: brief, brief parser, facts, claims, fact gate, grounding, script, slots, workflow steps | Basis for the project and brief layer; the fact gate maps directly to "never invent product specs" |
| `content_intelligence` | 12.4k | Model routing (`TaskProfile`, `RemotePolicy`, `ProviderCostSpec`, ledger, loopback LLM for Ollama/llama.cpp) | Reuse as the model-routing layer; add registry and budgets |
| `editing_intelligence` | 13.7k | Story and edit decisions; `narrative.py` for Shorts order (hook, context, items, payoff, CTA) | Story editor core |
| `edit_plan_compiler` | 6.7k | Compiles edit decisions into a plan (punch-ins, focus, card blur) | Plan to timeline |
| `timeline_builder` | 6.5k | Builds the timeline | Timeline engine |
| `motion_graphics_engine` | 14.0k | Plans and renders motion graphics as HyperFrames HTML compositions; scene-part catalog (charts, creator, fx, interface, paper, process, typography), skins, presets, QC | Motion-graphics catalogue |
| `vfx_engine` | 7.0k | VFX plans as JSON; FFmpeg keyer, filter graph, FX catalog. Docstring states no matting or inpainting model ships | VFX core; matting must come from elsewhere |
| `caption_engine` | 5.1k | Caption plans, cues, segmentation, emphasis selection, layout, QC | Dynamic captions |
| `audio_intelligence` | 7.7k | Speech and acoustic analysis (WhisperX, parselmouth) | Transcription and word timing |
| `audio_improvement`, `audio_mix_engine`, `music_and_sound_design` | 3.3k, 4.2k, 7.9k | Speech enhancement, mixing, loudness, music and SFX | Audio engine |
| `video_intelligence` | 12.1k | MediaPipe faces, OCR, CLIP, scene analysis | Footage analyst |
| `reframing_intelligence` | 5.7k | Face-tracking reframe; `shorts_talking_head` profile | 9:16 reframing |
| `media_library`, `asset_relationships` | 7.2k, 5.4k | Asset catalog, derived assets, relationships | Asset library |
| `visual_asset_generation` | 5.6k | Hosted image generation, background removal (default `birefnet-general-lite`) | Generated visuals, cutouts |
| `quality_control`, `export_validation`, `media_pipeline` | 5.4k, 2.5k, 9.7k | QC, export validation, pipeline executors, Short gate | QC engine |
| `proxy_manager`, `render_manager` | 4.2k, 2.7k | Proxies, render jobs | Preview and render |
| `resolve_adapter`, `resolve_export` | 8.8k, 1.8k | Builds DaVinci Resolve timelines (including Fusion cards) and exports | Optional Resolve integration |
| `spoken_truth`, `style_memory`, `style_gate`, `revision_engine` | 2.0k, 2.2k, 0.2k, 5.1k | Spoken-claim checking, style memory, revisions | Creative profile and reversible edits |
| `opportunity_engine` | 7.2k | Editing-opportunity catalog (180 types in data) and scene composer | Creative director |

Other modules (`thumbnail_design`, `brochure_show`, `screen_recording_intelligence`, `continuity_intelligence`, `pacing_intelligence`, `transition_engine`, `story_architecture`, `video_improvement`, `visual_style_engine`, `audio_visual_alignment`, `broll_intelligence`, `control_center`, `review_orchestrator`, `workspace`) exist; each needs a short Phase 0b read before reuse decisions.

### 3.2 AI integration (names only)

Environment variables present in `media-house/.env`: `MEDIA_HOUSE_SECRET_GEMINI_API_KEY`, `MEDIA_HOUSE_SECRET_GROQ_API_KEY`, `MEDIA_HOUSE_SECRET_OPENROUTER_API_KEY`, `MEDIA_HOUSE_AI__IMAGE_GENERATION_ENABLED`, `MEDIA_HOUSE_AI__ALLOW_THUMBNAIL_UPLOAD`. All three key variables are set. Values were never printed. See `AI_PROVIDER_INVENTORY.md`.

### 3.3 Known limitations and risks (media-house)

- README is stale; trust `ARCHITECTURE.md`, `CLAUDE.md` and the code.
- 625 uncommitted paths. Reuse must pin a commit or snapshot, not the live working tree.
- Heavy dependencies (torch 2.8, whisperx, rembg) make installs large and CPU-bound here.
- Windows Smart App Control blocked `parselmouth` mid-session once (documented in `docs/shorts-engine/README.md`); the code now degrades.
- HyperFrames needs Node and a pinned headless Chrome download. Its stated licences: HyperFrames Apache-2.0, GSAP "Standard no charge". *Unverified*: confirm GSAP terms for the intended use.
- The Shorts evaluation log shows open issues (for example `longest_still_s` failing at v13). The engine is capable, not finished.
- Strict architecture rules apply to anything added inside media-house.

## 4. pyro-meme-factory

**Location:** `../pyro-meme-factory`. **Git repository with remote `MEscape/pyro-meme-factory`, no commits before 2026-11-28.** Python, `requirements.txt` (no lockfile). About 21k lines in `pyro_factory/`, 14 test files, 177 MB total of which 164 MB is `library/` media. Runtime SQLite DB `runtime/pyro_factory.db` with several schema-migration backups.

**Packages (lines):** `ui` 10.2k (25 files), `publish` 3.0k, `library` 2.1k, `discovery` 0.9k, `render` 1.0k, `video` 0.8k, `scoring` 0.5k, `review` 0.6k, `ai` 0.3k, plus `analyzer.py`, `db.py`, `cli.py`, `config.py`.

**Dependencies:** requests, yt-dlp[curl-cffi], imageio-ffmpeg, opencv-python-headless, rapidocr-onnxruntime, imagehash, PySide6 Essentials/Addons/WebEngine, rembg; optional TikTokApi and playwright.

| Feature | Location | Notes |
|---|---|---|
| Background cutout with stored mask | `library/cutout.py` | rembg session, per-video mask, preview frame |
| Greenscreen detection | `library/greenscreen.py` | colour-fraction heuristic |
| Object tracking | `library/tracking.py` | candidates by components and IoU, feature-based tracking from a reference frame |
| Text motion measurement | `library/textmotion.py` | measures how source text moved via OCR |
| 9:16 compositor and export | `render/compose.py`, `render/export.py` | the live preview is drawn by the same code that renders the file; FFmpeg audio mix and filter graph; cancel support |
| OpenRouter client | `ai/client.py` | thin client, key from environment, error scrubbing, cost and token accounting in `AiResult` |
| YouTube publishing | `publish/` | OAuth, uploads, presets, validation |
| UI | `ui/` | dark theme, components, player, gallery, prepare view; `docs/DESIGN_SYSTEM.md` |

**Limitations:** its `.gitignore` pattern `library/` also hid the `pyro_factory/library` source package (fixed by anchoring it to `/library/`), no lockfile, single-purpose data model (meme templates), UI code is 40% of the codebase and tied to its data model, secrets in `.env` inside the project folder, 14 test files for 21k lines.

## 5. Reuse decisions (summary)

Detailed table with location, purpose, dependencies and recommended action: `REUSE_STRATEGY.md`.

## 6. Open audit items (Phase 0b)

1. Run both test suites and record pass/fail, runtime and flaky tests.
2. Run `uv run python scripts/check.py` in media-house on a copy or snapshot.
3. Read the module docs of the 14 modules not yet read.
4. Confirm how media-house previews video (its `presentation` layer) versus pyro-meme-factory's compositor.
5. Check media-house `docs/resolve-handoff` and `docs/vfx` for the actual Resolve export format and the VFX gaps.
6. Evaluate `jg` against `Grep` on these repositories (task in `AI_TOOL_EVALUATION.md`).
7. Reference Shorts: not analyzed. See `REFERENCE_ANALYSIS.md`.
