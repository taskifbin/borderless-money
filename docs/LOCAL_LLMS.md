# Local LLMs — honest inventory

**Status:** Single OpenAI-compatible gateway (Ollama-compatible via base URL override). No local model zoo is shipped.

## What is genuinely implemented

- **LLM gateway:** `backend/app/services/llm.py:49` `base = os.environ.get("XPAY_LLM_BASE_URL", "https://api.openai.com/v1")` with `XPAY_LLM_API_KEY` + `XPAY_LLM_MODEL` (default `gpt-4o-mini` at `backend/app/services/llm.py:50`).
- **Ollama compatibility:** Set `XPAY_LLM_BASE_URL=http://localhost:11434/v1` to route through a local Ollama instance without code change (OpenAI-compatible endpoint). Documented in `AGENT.md:109` and `README.md:132`.
- **No embedded models:** `backend/ml/` contains only the GNN fraud model (`train_gnn.py`, `model.pt`), no `*.gguf` or `Modelfile`. `scripts/` has no `ollama_models.sh` by default.
- **Check what you have:**

```bash
curl -s http://localhost:11434/api/tags | jq
docker ps | grep ollama
grep -rn "XPAY_LLM" backend/app/services/llm.py
```

## To run fully local

```bash
# 1. Install Ollama (https://ollama.com)
# 2. Pull a model you choose (example)
ollama pull llama3.2:3b
# 3. Point xPay at it
XPAY_LLM_BASE_URL=http://localhost:11434/v1 XPAY_LLM_MODEL=llama3.2:3b docker compose up -d --build
```

Health check:

```bash
./scripts/ollama_models.sh  # lists local models + checks base URL reachability (if present)
curl -s http://localhost:11434/v1/models | jq
```

## Form guidance

- If the submission form lists `Local LLM runtimes 6 / Local models 5`, reduce to **1 runtime (Ollama-compatible gateway) and 0–1 local models** (uses `gpt-4o-mini` by default; local model when user pulls one) unless you add real `docker-compose.yml` `ollama` service + scripts.
- Do not create fake Modelfiles to inflate counts.
