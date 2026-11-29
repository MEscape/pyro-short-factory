#!/bin/bash
cd "$(dirname "$0")/.."
bash scripts_dev/run_hammer.sh
export UV_SYSTEM_CERTS=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8
rm -rf docs/evidence/aldi_final
uv run python -u scripts_dev/run_loop.py /c/Users/L14/Downloads/shorts/f1-feuerwerk-aldi-short.MP4 projects/aldi_auto projects/aldi_auto/final2.mp4 docs/evidence/aldi_final 1 > scratch_tmp/final_aldi.log 2>&1
