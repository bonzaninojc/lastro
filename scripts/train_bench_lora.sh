#!/usr/bin/env sh
set -eu
iters=${LASTRO_LORA_ITERS:-128}
test -s runs/lastro-bench/audit.json || python3 -m scripts.build_bench
.venv-mlx/bin/mlx_lm.lora --model runs/qwen-1.5b --train --data runs/lastro-bench \
  --adapter-path runs/adapter-bench --mask-prompt --num-layers 8 --iters "$iters" --batch-size 2 \
  --learning-rate 0.00005 --max-seq-length 1536 --val-batches 4 --steps-per-eval "$iters" \
  --steps-per-report 16 --save-every "$iters" --seed 42
