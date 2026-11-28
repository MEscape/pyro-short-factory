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
