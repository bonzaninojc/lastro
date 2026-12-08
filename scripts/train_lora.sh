#!/usr/bin/env sh
set -eu
python3 -m scripts.prepare_lora
.venv-mlx/bin/mlx_lm.lora --model runs/qwen-1.5b --train --data runs/training \
  --adapter-path runs/adapter --mask-prompt --num-layers 8 --iters 36 --batch-size 1 \
  --learning-rate 0.0001 --max-seq-length 1536 --val-batches 2 --steps-per-eval 18 \
  --steps-per-report 6 --save-every 36 --seed 42
