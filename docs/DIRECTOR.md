# The Director

How a raw talking recording becomes a directed Short. Code: `director/`. Rendering: `docs/RENDERING.md`. Targets and references: `docs/REFERENCE_ANALYSIS.md`.

## Flow

```
raw recording ──► prepare (probe, Groq transcript, story split, named products and their photos)
              ──► plan (DirectorPlan): language-model director (Claude Sonnet via OpenRouter) or rules director
              ──► validate and repair: facts spoken, max still, variety of transitions, footage share, cuts on beats
              ──► resolve pictures: project assets, shared library, legal stock fetch + vision check
              ──► render graph (parallel jobs) ──► render record + metrics
              ──► independent vision review (Gemini or Claude Sonnet) ──► feedback ──► next round
```

## DirectorPlan (`director/plan.py`)

Shots that cover the speech without gaps. Each shot: `visual` (speaker, product_image, flyer, logo_card, stock_video, product_video, payoff, meme, fx_card, text_card with asset id or search query), `camera`, `transition_in`, `graphics` (catalogue skins with parameters), `sfx`, `effects` (VFX), `intent` and `reason`. Plan level: music mood, `avoid` (what the director deliberately left out), notes. `fact_violations` refuses numbers on screen that were not spoken.

## Who decides what

- **Language-model director** (`director/llm.py`, route `director_plan`): sees the numbered words with times, the detected products and retailers, supplied footage and six frames of the raw recording, and the owner's approved preferences (`creative/learning.py`). It answers with compact JSON; `build_plan` validates it (word ranges, known skins, known visual kinds, product pictures that exist, transitions that exist, unspoken numbers dropped) and notes every repair. If the answer is unusable the rules plan stays.
- **Rules director** (`director/rules.py`): deterministic, free, used as the fallback and the base. Cuts every 0.8 to 1.9 s just before the word they illustrate; products and retailers by name, prices and numbers as spoken, firework words as footage, otherwise speaker punch-ins and cards.
- **Repair** (`director/repair.py`): shots over 2.2 s become punch-in match cuts; at least four transition kinds; footage share at least 22 %; cuts move to the nearest beat (at most 90 ms) when music is chosen.
- **Executor** (`director/execute.py`): deterministic; nothing the model writes reaches the renderer without validation.

## Render, review, improve (`director/loop.py`)

Each round renders, measures (`quality/rhythm.py` from the render record and from the pixels), reviews (`director/review.py`: two contact sheets and the metrics go to a vision model of another family than the director) and feeds issues and failed metrics into the next plan. At least three rounds run; evidence per round is written to `docs/evidence/<clip>/round_N/` (metrics, review, plan, contact sheet). Model cost is in the ledger of the project.

## Edits afterwards

All edits are operations on the plan (`project/plan_ops.py`), by hand in the studio, by plain language (`creative/plan_actions.py`), by timestamp plan (`director/edit_plan.py`) or by an agent; every one is reversible, and an AI actor cannot change what a person set by hand.
