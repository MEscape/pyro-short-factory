#!/bin/bash
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
rm -rf docs/evidence/hammer
uv run python -u scripts_dev/run_loop.py /c/Users/L14/Downloads/shorts/lautester-single-shot-short.MP4 projects/hammer_auto projects/hammer_auto/final.mp4 docs/evidence/hammer 3 > scratch_tmp/loop_hammer.log 2>&1
