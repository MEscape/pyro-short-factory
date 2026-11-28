# Tool evaluation

What was tried on this machine (Windows 11, 31 GB RAM, AMD integrated graphics, no CUDA), what was adopted and what was left out. Tools are adopted for measured value, not because they are new.

## Essential (in use)

| Tool | Job | Evidence |
|---|---|---|
| **FFmpeg 9.0.2** | cutting, loudness, mixing, muxing, probing, QC measurement | every build |
| **HyperFrames 0.9.5** (HTML + GSAP, headless Chrome; Apache-2.0, GSAP no-charge licence) | animated graphics, 1080x1920 at 30 fps | renders both Shorts; snapshots give frame checks; installed once by media-house |
| **Groq Whisper large-v3-turbo** | German speech with word timestamps | 0.5 to 0.9 s for 52 to 87 s of audio; local WhisperX would run on CPU here. The product-name errors it makes are handled by `creative/lexicon.py` |
| **OpenRouter** | all language-model calls, with data-collection denied | see `AI_MODEL_ROUTING.md` |
| **Pillow + NumPy** | white-background cutouts, procedural paper texture, synthesized audio | tests and builds |
| **yt-dlp (as a library)** | credited download of third-party footage and fetching of images by URL | Windows application control blocks the `.exe`, the Python module works |
| **claude-agent-sdk, mcp** | in-app agent and controlled tool interface | verified live, see `AGENT_INTEGRATION.md` |
| **ruff, pytest, commitlint** | code quality and commit messages | mypy cannot run here (blocked compiled library), so strict typing is unverified |

## Evaluated: jevgrep (`jg` 0.8.0)

Setup on this machine: installed, configured with a TypeSafe provider (`jg doctor` passes).

Test: three behaviour questions on this repository (48 source files), compared with keyword search.

| Question | `jg` | keyword search |
|---|---|---|
| where is the rule that stops invented speech | correct file first (`operations.py`), 24 files returned, 29 s | `grep validate_speech_rule`: 3 hits, 0.2 s |
| where is the final loudness target set | correct file first (`mix.py`), 7 files, 14 s | `grep TARGET_LUFS`: 3 hits, 0.2 s |
| what decides painting order of graphics | correct file first (`compose.py`), 14 files, 19 s | `grep "LAYER ="`: 1 hit, 0.2 s |

Findings:

- It found the right file first 3 of 3 times, but needed 14 to 29 seconds and returned many extra files.
- It sends repository content to an external provider. `jg files` lists what it may read and showed no `.env`, but it is still source code leaving the machine.
- Value appears when the vocabulary is unknown (a new contributor, a big repository such as media-house at 275k lines). For a repository you know, keyword search is faster, free and private.
- **Decision: optional development tool, not part of Pyro Studio.** Never run it in folders that hold footage, product data or credentials (`projects/`, `references/`). Install `rg` and `fd` if a faster local search is wanted; they are not installed here and not needed yet.
- Not measured: cost per query, behaviour on media-house's 5 GB folder.

## Evaluated and not adopted (yet)

| Tool | Reason |
|---|---|
| Remotion | HyperFrames already installed and licensed for this use; Remotion would add a React toolchain for no gain |
| Local WhisperX | CPU only here; the cloud service is faster and the audio is the creator's own voice recording. Offer as a privacy option later |
| rembg / BiRefNet for product photos | shop photos with white backgrounds are handled deterministically by `assets/cutout.py`; use a matting model only for busy backgrounds (media-house has one) |
| Vector database | see `KNOWLEDGE_AND_RETRIEVAL.md` |
| ast-grep, Semgrep, language-server indexing | no need at 90 files; revisit if the code grows 10x |

## Not yet evaluated

- Image generation for diagrams (Gemini image models are reachable with the existing key; no code uses them).
- Object tracking and tracked blur for the VFX part of the plan; the pyro-meme-factory tracking code is the starting point.
- Forced alignment and music separation; word timestamps from Whisper have been accurate enough for captions so far.
