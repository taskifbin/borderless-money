#!/bin/bash
echo "Ollama models on this host:"
if command -v ollama >/dev/null 2>&1; then
  ollama list 2>&1 || echo "ollama not running"
  echo "--- base URL check ---"
  curl -s http://localhost:11434/v1/models 2>&1 | head -n 20 || echo "Ollama not reachable at http://localhost:11434"
else
  echo "ollama not installed — see docs/LOCAL_LLMS.md"
fi
echo "--- env ---"
grep -n "XPAY_LLM" /home/taskifbin/Documents/Ai/Hema/backend/app/services/llm.py 2>&1 | head -n 20
