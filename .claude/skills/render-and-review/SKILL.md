---
name: render-and-review
description: Render a Short through the director loop, measure the rhythm, look at the frames and improve. Use when asked to make, redo or improve a Short or to check whether a change helped.
---

# Render, look, measure, improve

1. Run the loop on a recording (three rounds by default, language-model director plus independent vision review):
   `uv run python -u scripts_dev/run_loop.py <raw.mp4> projects/<name> projects/<name>/final.mp4 docs/evidence/<name> 3`
   Add `--no-llm` for the rules director only (free, deterministic). Keys come from media-house's `.env` through `ai/session.py`; never print them.
2. Per round it writes `docs/evidence/<name>/round_N/{metrics.json,review.json,plan.json,contact_sheet.jpg}`.
3. **Look at the frames** (`scripts_dev/sheet.py video out.jpg 12 36`, then view the image). Metrics and QC alone missed most real defects: empty frames, wrong B-roll, cropped tags.
4. Targets (`quality/rhythm.py`): shot changes per second at least 0.7, visual events per second at least 1.2, longest still at most 2.5 s, at least 4 transition kinds, speaker at most 40 %, footage at least 20 %, loudness -15 to -10.5 LUFS.
5. Fix causes in code, not in the plan file: a plan is data that the director regenerates.
6. Sound cannot be heard here: judge by `quality/pixel_qc.py` (masking, gaps, sfx density) and LUFS, and say so.
