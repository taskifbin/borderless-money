#!/bin/bash
set -e
# vLLM OpenAI-compatible server on :8000
# Requires: pip install vllm
MODEL=${1:-Qwen/Qwen2.5-7B-Instruct}
echo "vLLM serve $MODEL on :8000"
python -m vllm.entrypoints.openai.api_server --model "$MODEL" --port 8000 --host 127.0.0.1
