#!/bin/bash
# One more round on each clip with the latest code (music levels, payoff, green-screen rejection)
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
rm -rf docs/evidence/aldi_final docs/evidence/hammer_final
uv run python -u scripts_dev/run_loop.py /c/Users/L14/Downloads/shorts/lautester-single-shot-short.MP4 projects/hammer_auto projects/hammer_auto/final2.mp4 docs/evidence/hammer_final 1 > scratch_tmp/final_hammer.log 2>&1
uv run python -u scripts_dev/run_loop.py /c/Users/L14/Downloads/shorts/f1-feuerwerk-aldi-short.MP4 projects/aldi_auto projects/aldi_auto/final2.mp4 docs/evidence/aldi_final 1 > scratch_tmp/final_aldi.log 2>&1
