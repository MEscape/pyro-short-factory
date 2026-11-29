# AI model routing

Status 2026-11-28. Implemented in `src/pyro_studio/ai/` and verified with live calls.

## How it works

`config/model_routes.json` maps a task to an ordered list of OpenRouter models plus the capabilities it needs (vision, JSON). Prices and capabilities come from `config/openrouter_models.json`, a snapshot written by `scripts_dev/refresh_models.py` (370 models, batch and free variants excluded). Loading fails if a route names a model that is not in the snapshot or lacks a needed capability.

`Router.complete(task, messages, schema)`:

1. estimates the cost of each candidate (pessimistic: 3 characters per token plus the maximum answer) and skips it if the project budget would be exceeded; if no candidate is affordable it raises `BudgetExceededError` before any call;
2. calls the first candidate through OpenRouter with `provider.data_collection = "deny"` (providers that keep or train on prompts are excluded) and `usage.include` for the real cost;
3. on a retryable failure (HTTP 408, 429, 5xx, network) or an answer that does not match the JSON schema, logs the call and tries the next candidate; a paid but unusable answer is still recorded; a non-retryable error (for example 401) stops at once;
4. writes tokens, dollars and latency to a SQLite ledger, never prompts or answers.

Anything deterministic does not use a model: cutting, timing, layout, loudness, QC and fact checks are code.

## Routes in use

| Task | First choice | Fallback | Why |
|---|---|---|---|
| `classify_asset` (vision) | `anthropic/claude-haiku-5.5` ($0.10 in / $0.50 out per M tokens, vision, JSON) | `google/gemini-2.5-flash-lite` ($0.10 / $0.40) | cheapest reliable vision with structured output |
| `extract_metadata` | `anthropic/claude-haiku-5.5` | `deepseek/deepseek-v4-flash` ($0.09 / $0.18) | routine extraction |
| `speech_cleanup` | `anthropic/claude-haiku-5.5` | `google/gemini-2.5-flash-lite` | wording-level work |
| `story_plan` (used by chat editing) | `anthropic/claude-sonnet-5.5` ($2 / $10) | `google/gemini-3.1-pro-preview` ($2 / $12) | needs to read German and reason about order |
| `creative_direction` | `anthropic/claude-sonnet-5.5` | `anthropic/claude-opus-5.5` ($4 / $20) | reserved for decisions that change the picture |
| `creative_review` | `google/gemini-3.1-pro-preview` | `deepseek/deepseek-v4-pro` | a different model family than the planner, so it does not share its blind spots |

Speech recognition is not an OpenRouter task: Groq `whisper-large-v3-turbo` is called directly (see `AI_COST_STRATEGY.md`).

## What has been verified live

- OpenRouter key works (paid tier, no spending limit set on the key; about $4.9 had been used before this project).
- `creative_review` on the Hammer plan: Gemini 3.1 Pro, 679 tokens in, 1311 out, $0.0171, verdict "good" with a German summary.
- `story_plan` on German chat edits: Sonnet 5.5, about $0.003 per call, correct actions both times (dry run and applied).
- Budget, fallback, schema validation and ledger behaviour are covered by unit tests with a fake transport (`tests/test_ai.py`).

## Not done

- **No benchmark across candidate models yet.** The order above is a reasoned choice from price, context size, vision and JSON support, not from measured quality on Pyro tasks. `docs/AI_EVALUATION_FRAMEWORK.md` describes how to compare; changing a route should wait for that comparison.
- Asset classification by vision is routed but no code calls it yet.
- Prompt caching is not used (prompts are short; revisit when the director prompt grows).
- Prices in the snapshot age; run `refresh_models.py` before relying on cost estimates.

## Benchmark on fixed Pyro cases (2026-11-28)

`scripts_dev/benchmark.py` runs every candidate of every benchmarked route on fixed cases (code: `ai/benchmark.py`, raw results `docs/AI_BENCHMARK.json`, table `docs/AI_BENCHMARK.md`). Scores are 0 to 1 from rule-based scorers, not from a judge model.

| Route | Case | Result |
|---|---|---|
| `extract_metadata` | spoken facts (caliber, NEM, no invented price) | Haiku 5.5 and DeepSeek V4 Flash both 1.0; DeepSeek about 3x faster |
| `speech_cleanup` | remove fillers, add nothing | Haiku and Gemini 2.5 Flash Lite both 1.0; Flash Lite cheapest |
| `classify_asset` | vision, product photo | Gemini 2.5 Flash Lite 0.8, Haiku 5.5 only 0.2 (wrong tags): **route reordered, Flash Lite first** |
| `frame_review` | finds defects in a real render | Gemini 3.1 Pro and Sonnet 5.5 both 1.0; Sonnet half the cost and a third of the time; Gemini often returns an answer cut by its own reasoning, so the route allows 7000 output tokens |
| `director_plan` | Aldi shot list (fact check, coverage, variety) | Sonnet 5.5 0.7 at about 0.08 USD; Gemini 3.1 Pro failed twice (answer cut or invalid JSON), kept only as fallback |

Cases not covered: `story_plan` and `creative_direction` (no labelled ground truth for story quality yet). A benchmark of five cases is a smoke test of the routes, not a ranking of the models.

## Caching and duplicate requests

`ai/cache.py`: identical requests (task, messages including images, candidate list) are answered from `ai_cache.db` of the project at no cost; concurrent identical requests make one call; routes with temperature above 0.3 (creative) are not cached unless the caller asks. Image parts count as a fixed 1500 tokens in the budget estimate, so a frame does not look like a 100 kB prompt. Context reduction: frames are sent at 300 to 400 px, the director sees numbered words instead of the whole transcript object.

### Second benchmark run (2026-11-29) and what it shows about variance

The same cases were run again with a `story_plan` case added (`ai/benchmark_story.py`; total cost of the run 0.20 USD). Results moved: `extract_metadata` Haiku 5.5 scored 0.2 (it had 1.0 before) while DeepSeek stayed at 1.0; `story_plan` (drop the first sentence) 1.0 for Sonnet 5.5 and Gemini 3.1 Pro; `classify_asset` Gemini 2.5 Flash Lite 0.8, Haiku 0.2 again; `frame_review` both 1.0; `director_plan` this time Sonnet 5.5 failed (answer unusable) and Gemini 3.1 Pro passed with 0.7 at 0.13 USD, the reverse of the first run. **One run per case is not a ranking**: a model that fails once is not unusable, and the routes keep a second candidate for exactly this reason (the director falls back to the rules plan if both fail). Repeating each case five times would be the next step; it was not done to stay inside the budget.

