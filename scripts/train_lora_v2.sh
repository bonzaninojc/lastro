#!/usr/bin/env sh
set -eu
python3 -m scripts.prepare_lora_v2
.venv-mlx/bin/mlx_lm.lora --model runs/qwen-1.5b --train --data runs/training-v2 \
  --adapter-path runs/adapter-v2 --mask-prompt --num-layers 8 --iters 52 --batch-size 1 \
  --learning-rate 0.00005 --max-seq-length 1536 --val-batches 2 --steps-per-eval 26 \
  --steps-per-report 13 --save-every 52 --seed 42
