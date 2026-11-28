#!/bin/bash
# Aldi then Hammer through the render-review-improve loop (3 rounds each), logs in scratch_tmp
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
rm -rf docs/evidence/aldi docs/evidence/hammer
uv run python -u scripts_dev/run_loop.py /c/Users/L14/Downloads/shorts/f1-feuerwerk-aldi-short.MP4 projects/aldi_auto projects/aldi_auto/final.mp4 docs/evidence/aldi 3 > scratch_tmp/loop_aldi4.log 2>&1
uv run python -u scripts_dev/run_loop.py /c/Users/L14/Downloads/shorts/lautester-single-shot-short.MP4 projects/hammer_auto projects/hammer_auto/final.mp4 docs/evidence/hammer 3 > scratch_tmp/loop_hammer.log 2>&1
