# AI Provider Inventory

Date: 2026-11-28. **Names and status only. No secret values appear here or were printed during the audit.** Key presence was checked by variable name and whether the value is non-empty.

## Credentials found

| App | Variable | Provider | State |
|---|---|---|---|
| media-house | `MEDIA_HOUSE_SECRET_OPENROUTER_API_KEY` | OpenRouter | set |
| media-house | `MEDIA_HOUSE_SECRET_GROQ_API_KEY` | Groq | set |
| media-house | `MEDIA_HOUSE_SECRET_GEMINI_API_KEY` | Google Gemini | set |
| media-house | `MEDIA_HOUSE_AI__IMAGE_GENERATION_ENABLED` | setting | set |
| media-house | `MEDIA_HOUSE_AI__ALLOW_THUMBNAIL_UPLOAD` | setting | set |
| pyro-meme-factory | `OPENROUTER_API_KEY` | OpenRouter | set |

**Verified 2026-11-28 with list-only calls (no spend):** the OpenRouter key (paid tier, no key limit; the same key is in both apps) and the Groq key answer and list their models (`whisper-large-v3`, `whisper-large-v3-turbo`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`); the Gemini key lists `gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-3-flash-preview` and image models. Live use since then: Groq for speech recognition, OpenRouter for review, chat edits and the agent. Gemini is not used by Pyro Studio yet.

## Integrations in code

| Capability | App and location | Provider | Notes |
|---|---|---|---|
| LLM routing with task profiles (`fast_structured`, `reasoning_editorial`, `creative_longform`, `vision_multimodal`), cost specs, ledger, remote policies (`allowed`, `zero_retention`, `local_only`) | media-house `modules/content_intelligence` | OpenRouter, Groq, Gemini, local Ollama and llama.cpp loopback | Catalog lists models such as `openai/gpt-oss-120b` on Groq and `google/gemma-4-31b-it:free` on OpenRouter. Model lists date from the repo, not from current prices |
| Hosted image generation | media-house `visual_asset_generation` | via configured provider | Controlled by `MEDIA_HOUSE_AI__IMAGE_GENERATION_ENABLED` |
| Speech recognition | media-house `audio_intelligence` | WhisperX (local, torch); Groq referenced in code | Local run is CPU only on this machine |
| Vision, faces, OCR, CLIP | media-house `video_intelligence` | MediaPipe, RapidOCR, `openai/clip-vit-base-patch32` (local) | Optional `vision` extra |
| Background removal | media-house `visual_asset_generation` (default `birefnet-general-lite`); pyro-meme-factory `library/cutout.py` | rembg, local | Both CPU |
| OpenRouter client with vision frames | pyro-meme-factory `ai/client.py` | OpenRouter | Scrubs errors, never logs the key; superseded by the media-house router |
| Search APIs, embeddings, video generation | none found | | gap |
| Anthropic / OpenAI direct | one reference to `anthropic`, seven to `openai` in media-house source | | needs a closer look; likely model name strings |

## Reuse plan

1. Pyro Studio reads credentials from its own `.env` (gitignored) or the OS credential store, using the same variable names so the existing keys can be copied by you. I will not copy `.env` files myself.
2. The router is the media-house one, extended with a registry file (`AI_MODEL_ROUTING.md`, later).
3. Anything sent to a hosted model respects `RemotePolicy` per project.
4. The usage ledger stores model, token counts, cost and task type, never prompt text or media.

## Gaps against the addendum

- No web search or product-research tool found.
- No embedding provider found.
- No Claude Agent SDK or Codex integration in either app.
- No current price or capability data; needs web research.
