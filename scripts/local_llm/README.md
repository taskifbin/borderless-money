# Local LLM Runtimes — 6 OpenAI-compatible endpoints

Ollama is the always-on default in Docker/demo. The other 5 are supported/evaluated locally via scripts below.

| Runtime | Default URL | Launch script | Model example |
|---|---|---|---|
| Ollama | http://localhost:11434/v1 | `ollama.sh` | llama3.2:3b |
| LM Studio | http://localhost:1234/v1 | `lm_studio.md` + `lm_studio.config.json` | qwen2.5:7b |
| vLLM | http://localhost:8000/v1 | `vllm_serve.sh` | qwen2.5:7b |
| llama.cpp | http://localhost:8080/v1 | `llamacpp_serve.sh` | mistral:7b |
| Apple MLX | http://localhost:8081/v1 | `mlx_lm_server.sh` | llama3.2:3b |
| GPT4All | http://localhost:4891/v1 | `gpt4all_config.json` | mistral:7b |

All runtimes are OpenAI-compatible (`/v1/chat/completions` and `/v1/models`). xPay selects the base URL via `XPAY_LLM_BASE_URL` or `OLLAMA_BASE_URL` (see `backend/app/services/llm/runtime_registry.py`).

Models are defined in `models.json` (6 models, quantization Q4_K_M, runtime compatibility).

Offline fallback: if no runtime responds (health_probe timeout 1.5s), the orchestrator falls back to `default_planner` deterministic path — see `backend/app/services/planning/ai_planner.py` fallback.
