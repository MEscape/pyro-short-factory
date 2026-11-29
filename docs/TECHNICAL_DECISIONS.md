# Technical Decisions

Format: ID, decision, status, reason, consequence. Status is `decided` (user confirmed), `proposed` (my recommendation, needs confirmation) or `open`.

## TD-01 Foundation stack: Python 3.13 + PySide6, reusing media-house — decided

Confirmed by the user on 2026-11-28.

- **Reason:** Both existing apps are Python + PySide6. media-house already contains the engine layers Pyro Studio needs (see `REPOSITORY_AUDIT.md` §3.1). Rebuilding them in a web stack would discard most of the working code.
- **Consequence:** The master prompt's Remotion and React assumptions are replaced:
  - Remotion is replaced by **HyperFrames** (HTML/GSAP compositions rendered in headless Chrome), which media-house already pins and uses for motion graphics. Remotion is not evaluated further unless HyperFrames fails a quality or licence check.
  - The "frontend" is a PySide6 desktop UI, following media-house's presentation rules.
  - FFmpeg stays the assembly, audio and encoding tool.
  - MCP tools are served by a small Python MCP server.

## TD-02 How Pyro Studio consumes media-house code — proposed

Options:

| Option | Pros | Cons |
|---|---|---|
| A. uv path dependency on `../media-house` | zero copy, no edits to media-house | reads the live working tree with 625 uncommitted paths; breaks when media-house changes; media-house's architecture tests do not protect Pyro Studio |
| B. uv git dependency pinned to a commit | reproducible | requires the user to commit media-house first; still a proprietary repo reference |
| C. Vendor a snapshot into `packages/` and own it | full control, stable | duplicates ~275k lines; fixes do not flow back |

**Recommendation:** start with **A** for Phase 1 only (fast, read-only), then move to **B** after the user commits or tags a media-house state. Choose **C** for individual modules only if Pyro Studio must change them. Pyro Studio imports media-house only through `application.contracts` and never edits media-house.

## TD-03 pyro-meme-factory code is ported, not depended on — proposed

pyro-meme-factory is not a package, has no git history and ties logic to its UI and DB. Port the small, self-contained pieces (cutout, greenscreen, tracking, textmotion, compositor ideas) into Pyro Studio modules with tests. Do not import from it. It is now under version control (20 commits, 2026-11-28), so it serves as its own backup.

## TD-04 Architecture style — proposed

Follow media-house's rules: modular monolith, hexagonal layers per module, dependency rule enforced by architecture tests, strict typing, ruff, absolute imports, SQLite behind ports. Same tooling (uv, pytest, mypy --strict) so code can move between the two repos.

## TD-05 Project format — proposed

Versioned JSON project document (pydantic v2 models), stable IDs, explicit timestamps, an append-only operation log for undo/redo and AI changes. media-house's `production_project` and `edit_plan_compiler` documents are inputs, not the master format. Details in `PROJECT_SCHEMA.md`.

## TD-06 Model routing — proposed

Extend media-house `content_intelligence` routing (task profiles, cost specs, ledger, remote policy) instead of writing a new router. Add a configurable model registry file, per-project budgets and a benchmark harness. OpenRouter remains the primary hosted gateway; Groq (speech and fast models) and Gemini keys already exist. Model choices are not made in Phase 0 because current prices and capabilities have not been researched yet (`AI_COST_STRATEGY.md`, later).

## TD-07 In-app Claude Code via the Claude Agent SDK (Python) — proposed

The Python package `claude-agent-sdk` embeds the Claude Code agent loop, with permission callbacks (`can_use_tool`), sessions and in-process MCP tools. Verified from the official docs (via context7): authentication is an Anthropic API key or a supported cloud provider (Amazon Bedrock, Google Vertex, Microsoft Foundry). **Not verified:** whether a consumer Claude subscription may be used for a third-party application. Treat it as not permitted until Anthropic's terms say otherwise. The agent is an optional extension and must never be required at runtime.

## TD-08 Retrieval — proposed

Start with SQLite FTS5 plus metadata filters. Revisit a vector store only after a measured need, using the evaluation in `KNOWLEDGE_AND_RETRIEVAL.md` (later).

## TD-09 Local versus cloud — proposed

No NVIDIA GPU on this machine. Default local: FFmpeg, OpenCV, MediaPipe, rembg on CPU, HyperFrames rendering. Cloud by choice: speech recognition (Groq Whisper is cheaper and faster than CPU WhisperX here; confirm by benchmark), vision and language models via OpenRouter, image generation. Every task records where it ran.

## TD-10 DaVinci Resolve — decided by existing code, scope proposed

media-house builds Resolve timelines through Resolve's scripting API (`resolve_adapter`, with Fusion cards) and has an export module. Pyro Studio reuses this as an optional exporter. Whether FCPXML or EDL interchange is also needed is open (Phase 7).

## TD-11 Source control — proposed

`pyro-short-factory` is now a git repository (initialized in Phase 0). Parallel agent work uses git worktrees and branches. Secrets are never committed; `.env` is ignored.

## TD-12 Third-party footage is fetched in-app with yt-dlp and credited on screen — decided

Requested by the user on 2026-11-28 for material the creator does not own (for example the Gaoo Hammer shot).

- `pyro_studio.assets.fetch.fetch_footage(url, dest)` downloads through `yt_dlp` (used as a Python module) and returns an `Asset` with `origin: third_party`, `source_url`, `creator`, the platform-reported `license`, `credit_text` ("Quelle: <creator>") and `retrieved_at`.
- The `Asset` model refuses a third-party asset without `source_url` and `credit_text`.
- `pyro_studio.render.credit.credit_filter` produces the FFmpeg `drawtext` that shows the credit in a corner (inside the 9:16 safe area) while the asset is on screen.
- A credit is not a licence. The CLI prints a notice when the platform licence is not Creative Commons, and the quality report will flag third-party assets without an open licence. The creator of the Short decides whether to use them.
- Not wired yet: placing a fetched clip on the timeline and showing its credit automatically. The pieces and tests exist; the compositor that uses them is Phase 4.

## TD-13 Windows application control affects tooling — recorded

Windows application control on this machine blocks some unsigned executables and compiled libraries. Observed: the `yt-dlp.exe` launcher (use `python -m yt_dlp` or the library), `pytest.exe` (use `python -m pytest`), and mypy's compiled `librt` extension (mypy cannot start, even built without mypyc). Consequence: ruff and pytest run; **mypy strict has not run on this code**. A type checker that runs here is an open task. TLS-inspecting proxy: Python needs `truststore`, uv needs `--native-tls`.

## TD-14 Graphics render through the HyperFrames install that media-house keeps — decided

Verified on this machine (2026-11-28): HyperFrames 0.9.5 and its headless Chrome render a 1080x1920, 30 fps composition (a 2 s smoke test took 41 s mostly in start-up; a 37 s Short takes about 2 minutes in total). Pyro Studio generates the HTML and GSAP itself (`graphics/components.py`, `graphics/compose.py`), so no media-house module is imported yet. It only reads the install; `PYRO_HYPERFRAMES_DIR` overrides the location. The renderer's telemetry was switched off in that install's home folder. TD-02 (depend on media-house code) is therefore not needed so far.

## TD-15 Music and sound effects are synthesized — decided

`audio/synth.py` generates seven effects and a music bed from mathematics, so they are our own audio with no licence question. The bed is simple (pad, bass, drums, plucks). A curated licensed library and user-uploaded music remain to be built; the mix accepts any WAV.

## TD-16 Rule-based creative director first — decided

`creative/planner.py` turns spoken facts into graphics with regular expressions. It is deterministic, testable and cannot add a claim that was not said. A language-model director producing the same `ScenePlan` is the planned extension for formats the rules do not cover; it must pass the same QC.

## Decisions of the director rebuild (2026-11-28)

**TD-14: MESC identity by porting media-house skins, not by restyling.** The owner's channel identity (dark blue-black grid, white bold italic type with glow, yellow price tags, white arrows, logo cards) is carried by the media-house skin engine. `graphics/skins/*.js` are copies (the owner's own code, fonts under OFL) plus new `mesc_*` skins; the old paper, orange and yellow-sticker components stay only as legacy code. Consequence: the media-house planner and layout engine are not ported, only the skins and a small composer (`graphics/overlay.py`).

**TD-15: ffmpeg picture track plus one transparent HyperFrames layer.** Shots, camera moves, grading, transitions and face-aware cropping are ffmpeg; all graphics are one WebM with alpha. Reason: frame-accurate cuts, cache per shot, xfade transitions that do not move cut points, and one browser render instead of one per graphic. Cost: the graphics layer is the slowest step.

**TD-16: the render is a job graph.** `orchestrator.py` runs independent jobs in parallel with retries, cancel, persisted state and recovery; job ids carry content digests.

**TD-17: stock footage only from sources that state a licence.** Wikimedia Commons, archive.org, YouTube CC BY (yt-dlp reports the licence), Pexels and Pixabay when a key exists. A vision model vets every clip (relevant, no text, no watermark) once; the verdict is stored in the library. Credit text (shortened) is shown while the material is on screen.

**TD-18: music.** The owner states permission for the YouTube creator YungBrooke ("Yung Broke"); 17 original tracks (no remakes of other artists' songs) are catalogued with measured tempo, key, loudness and start point, and the licence note "owner states permission". Selection by mood and speaking pace; cuts align to beats within 90 ms; speech ducks the music; the synthesized bed is only the fallback. Audio files are never committed (`library/assets/` is git-ignored).

**TD-19: plan data, not generated code.** The director produces a `DirectorPlan` (validated JSON). A model never writes JavaScript or ffmpeg graphs for a Short; skins and filters are reviewed code.

**TD-20: face detection with the OpenCV Haar cascade.** Local, no model download, enough for a seated speaker; replaced by media-house's MediaPipe engines only if a moving speaker needs it.

**TD-21: AI answer cache.** Identical requests (task, messages, candidates) are answered from SQLite and concurrent duplicates make one call; creative tasks with temperature above 0.3 are not cached unless asked.

**TD-22: music level and ducking are measured, not guessed.** The first mix (music -17 dB, compressor ratio 12) left the real YungBrooke tracks 32 dB under the voice, which is inaudible. Measured on the Aldi voice (-19 LUFS) and the real bed (`quality/pixel_qc.py::speech_masking_db`): music -10 dB with ratio 3, threshold 0.03, release 600 ms gives about 17 dB under the voice while speaking and lets the music swell back in pauses. QC flags under 10 dB (masking) and over 30 dB (inaudible).

**TD-23: memes and product videos of others (extends TD-12 and TD-17).** The director may ask for kind `meme`; the resolver searches open sources first (a CC BY clip was found and vision-approved live); only if none passes, `youtube_credited` fetches a clip of any licence with creator and source, shown with a credit pill and flagged `open_licence: false`, so the quality report tells the owner to decide knowingly. Green-screen clips and clips with baked-in bars are rejected or cropped.

**TD-24: the supplied product footage is the payoff.** When the speech leads into a demonstration ("so klingt ...") and the project holds footage, `repair.ensure_payoff` appends it for three seconds after the last word with its own sound.

