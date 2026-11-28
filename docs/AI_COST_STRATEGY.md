# AI cost strategy

Goal: best output per euro, not the lowest token price. Measured on 2026-11-28.

## What a finished Short costs

| Step | Where it runs | Measured cost |
|---|---|---|
| Speech recognition, 52 s and 87 s of German | Groq Whisper large-v3-turbo (cloud) | 0.5 to 0.9 s per clip; Groq reported no charge on this key's tier. Check your plan before scaling |
| Cutting, planning, captions, layout, mix, QC | local code | $0 |
| Picture render | local HyperFrames (CPU) | $0; about 1 to 2 minutes per Short |
| Music and sound effects | local synthesis | $0 |
| Chat edit (German request) | Claude Sonnet 5.5 | about $0.003 per call |
| Independent review | Gemini 3.1 Pro | $0.017 per review |
| Creative agent session (create a new component) | Claude Sonnet 5.5 via OpenRouter | $0.071 for 14 turns, including previews |

The Aldi Short's ledger shows `usd_per_minute` of about 0.017 after two chat calls; the Hammer Short used no model at all. A normal Short therefore costs under one cent in models unless a review or agent session is run.

## Controls in place

- **Per-project budget** (`project_budget_usd`, default $2.00) checked before every call with a pessimistic estimate; calls that would exceed it are refused, not made.
- **Hard caps on agents**: `max_budget_usd` (default $0.50) and `max_turns` (25) on every Claude Agent SDK session.
- **Ledger** (`ai_ledger.db` in each project): task, model, tokens, dollars, latency, success. No prompts or answers are stored. `pyro-studio ai-usage` prints it by model.
- **Cheapest sufficient model first**, expensive models only on routes where wording or judgement changes the result.
- **Deterministic code instead of models** for everything that can be computed.
- **Reuse**: the project keeps the transcript and the story, so a rerun never pays for recognition twice; a failed model answer is logged but not repeated blindly.

## Where money could be wasted (watch list)

- An agent session that loops on previews: each preview costs tokens for the image. The turn and budget caps bound it.
- `creative_review` on Gemini 3.1 Pro produced 1311 output tokens for a 2-sentence verdict (hidden reasoning). If reviews become routine, benchmark a cheaper reviewer.
- Image generation is not wired in; when it is, give it its own route and a per-Short image budget.

## Not verified

- Groq's current price and limits for the account in use were not checked; the key answers.
- No measurement of cost with prompt caching (not used).
