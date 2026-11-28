# AI evaluation framework

Quality is measured, so a change (a prompt, a model, a layout rule) can be judged by numbers and by looking at frames. Implemented in `quality/checks.py`, `quality/evaluation.py` and the `evaluate`, `review` and `ai-usage` commands.

## Layers of checking

1. **Build-time QC** (`check_video`): 1080x1920 H.264 yuv420p, duration equals the plan, loudness within 1.5 LU of -14 LUFS, true peak, long silences, black runs, overlapping graphics, safe area, numbers on screen spoken within 3 s, licence warnings for third-party assets. Errors fail the build; warnings are shown.
2. **Metrics** (`evaluate`):
   - `fact_recall`: share of spoken numbers that appear in a graphic
   - `fact_precision`: share of numbers in graphics that were said (1.0 means none invented)
   - `caption_coverage`: share of spoken words inside a caption window
   - `graphics_per_second` and `longest_still_s`: pacing
   - `usd_per_minute`: model cost per finished minute
3. **Independent model review** (`review`): a different model family reads the spoken text and the graphics list and reports issues with severity. It advises; it never edits.
4. **Looking at frames**: contact sheets from the real render. This caught defects that every automatic check missed: hidden stickers (stacking order), text colliding with captions, a speech-to-text misspelling on screen, products too high on the screen.

## Results on the two supplied recordings (2026-11-28)

| | Aldi list video | Hammer single product |
|---|---|---|
| Duration | 22.3 s (after one chat edit) | 36.9 s |
| fact_recall / fact_precision | 1.0 / 1.0 | 1.0 / 1.0 |
| caption_coverage | 0.92 | 1.0 |
| graphics per second | 0.67 | 0.27 |
| longest still | 2.85 s | 8.6 s (the payoff clip) |
| model cost per minute | $0.017 | $0 |
| QC | ok | ok (warnings: standard licence on two third-party assets, night shots black) |

The references run at roughly 0.5 to 1 graphics per second. The Aldi Short is in range; **the Hammer Short is under-animated in its explanation part** and is the next thing to improve (more beats between spoken facts).

## Bugs the framework caught (each now has a regression test)

- Final mix true peak of +0.3 dB after loud footage overlapped effects (QC): limiter added.
- Prices rendered as `899 €` instead of `8,99 €` (planner test): normalisation stripped the comma.
- Price sticker and age badge hidden behind the product (frame review): paint order by component.
- `--item` option parsed but never passed on (a real build showed text cards): wired and tested.
- Metric `fact_precision` 0.0 on plans saved before timed words existed (first run): now reported as unknown.

## What is not covered

- **No ground truth for story quality.** Cuts are judged by the speech rule (no invented words) and by looking, not by an accuracy score. Next step: hand-label 5 raw clips with the sentences a human editor would keep, then score segment keep/drop agreement.
- **No automatic pixel-level checks** (cropped text, unreadable contrast); layout QC reads plan geometry, not the frame.
- **No model benchmark.** Candidate models per task are not yet compared on Pyro tasks (story edits, review, asset classification). Procedure: fix 10 to 20 cases with expected structured answers, run every candidate through `Router`, record schema validity, correctness, cost and latency, and change a route only if a candidate is better on all three that matter for the task.
- **Human approval rate** is not recorded; `ops.jsonl` records who made each change, but accepting or rejecting an AI proposal is not logged separately.
- The audio is judged by loudness and peak numbers, not by ear.

## Rule for changes to prompts, models and rules

Compare against the existing recordings and tests before adopting a change; keep the old route or prompt until the comparison is written down. Learning from approvals may propose rule changes but never applies them without a person.

## Layers added with the director (2026-11-28)

| Layer | What | Where |
|---|---|---|
| Rhythm | shot changes per second, visual events per second, longest still, transition kinds, speaker and footage share, loudness; from the render record and from the pixels | `quality/rhythm.py`, targets in `docs/REFERENCE_ANALYSIS.md` |
| Pixel and mix QC | black and frozen stretches, text touching the edge (alpha of the graphics layer), bright caption band, speech masking, music gaps, effect clutter, sfx overuse, repeated assets | `quality/pixel_qc.py` |
| Independent vision review | two contact sheets plus metrics to a model of another family; scores for hook, rhythm, relevance, identity, readability, polish and a defect list with times | `director/review.py`, per round in `docs/evidence/<clip>/round_N/review.json` |
| Asset check | each stock clip: relevant, no text, no watermark, quality | `assets/recognise.py` |
| Model benchmark | fixed cases per route | `ai/benchmark.py`, `docs/AI_BENCHMARK.md` |
| Approved and rejected decisions | creative profile with approval, scopes global, project, context | `creative/learning.py` |

What the review cannot do: hear. Sound is judged by measurements only (loudness, masking, gaps, sfx density, sync of effects to cuts).
