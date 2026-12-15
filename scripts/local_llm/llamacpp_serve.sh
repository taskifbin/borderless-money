#!/bin/bash
set -e
# llama.cpp llama-server on :8080 — requires gguf at ./models/*.gguf
MODEL=${1:-./models/mistral-7b-instruct-v0.3.Q4_K_M.gguf}
echo "llama.cpp serve $MODEL on :8080"
if ! command -v llama-server >/dev/null 2>&1; then
  echo "llama-server not found — build llama.cpp (https://github.com/ggerganov/llama.cpp)"
  exit 1
fi
llama-server -m "$MODEL" --port 8080 --host 127.0.0.1
