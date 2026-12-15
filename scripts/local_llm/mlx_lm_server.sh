#!/bin/bash
set -e
# Apple MLX server on :8081 — Apple Silicon only
# Requires: pip install mlx-lm
MODEL=${1:-mlx-community/Llama-3.2-3B-Instruct-4bit}
echo "MLX serve $MODEL on :8081"
python -m mlx_lm.server --model "$MODEL" --port 8081 --host 127.0.0.1
