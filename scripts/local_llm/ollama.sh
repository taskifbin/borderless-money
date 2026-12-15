#!/bin/bash
set -e
echo "Ollama — pull 6 models (requires ollama installed)"
# Keep model names exactly as in models.json
MODELS=("deepseek-r1:7b" "qwen2.5:7b" "glm4:9b" "kimi-vl:a3b" "llama3.2:3b" "mistral:7b")
if ! command -v ollama >/dev/null 2>&1; then
  echo "ollama not installed — https://ollama.com"
  exit 1
fi
ollama serve >/tmp/ollama.log 2>&1 &
sleep 2
for m in "${MODELS[@]}"; do
  echo "pull $m"
  ollama pull "$m" || echo "failed $m"
done
echo "Models pulled. Check: curl -s http://localhost:11434/api/tags | jq"
curl -s http://localhost:11434/v1/models | jq 2>&1 | head -n 20 || true
