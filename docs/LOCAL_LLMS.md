# Local LLMs — 6 runtimes, 6 models

**Status:** Ollama is the always-on default in Docker/demo; 5 additional runtimes are supported/evaluated locally via `scripts/local_llm/` and OpenAI-compatible endpoints.

## Active default in Docker/demo

- **Ollama** `http://localhost:11434/v1` (or `OLLAMA_BASE_URL` / `XPAY_LLM_BASE_URL`) — `scripts/local_llm/ollama.sh` pulls 6 models, `backend/app/services/llm/runtime_registry.py` resolves `ollama` as fallback.
- Models pulled via `ollama.sh` — same 6 names as `scripts/local_llm/models.json`.
- Health check: `curl -s http://localhost:11434/v1/models | jq` — `runtime_registry.health_probe("ollama")` with 1.5s timeout, graceful fallback to `default_planner` when offline (`backend/app/services/planning/ai_planner.py` fallback).

## Supported / locally evaluated runtimes (6)

| Runtime | Default URL | Launch script / config | Notes |
|---|---|---|---|
| Ollama | http://localhost:11434/v1 | `scripts/local_llm/ollama.sh` | Always-on default; `ollama serve` + `ollama pull` 6 models |
| LM Studio | http://localhost:1234/v1 | `scripts/local_llm/lm_studio.md` + `lm_studio.config.json` | OpenAI-compatible server, port 1234, CORS true |
| vLLM | http://localhost:8000/v1 | `scripts/local_llm/vllm_serve.sh` | `python -m vllm.entrypoints.openai.api_server --model Qwen/Qwen2.5-7B-Instruct` |
| llama.cpp | http://localhost:8080/v1 | `scripts/local_llm/llamacpp_serve.sh` | `llama-server -m *.gguf --port 8080` |
| Apple MLX | http://localhost:8081/v1 | `scripts/local_llm/mlx_lm_server.sh` | `python -m mlx_lm.server --model mlx-community/Llama-3.2-3B-Instruct-4bit` (Apple Silicon) |
| GPT4All | http://localhost:4891/v1 | `scripts/local_llm/gpt4all_config.json` | Local API :4891, models mistral:7b / llama3.2:3b |

All endpoints are OpenAI-compatible (`/v1/chat/completions`, `/v1/models`). Registry at `backend/app/services/llm/runtime_registry.py` (`resolve_runtime`, `health_probe`).

## Models (6)

| Model id | Family | Quantization | Compatible runtimes |
|---|---|---|---|
| deepseek-r1:7b | DeepSeek-R1-Distill-Qwen-7B | Q4_K_M | ollama, lm_studio, vllm, llamacpp |
| qwen2.5:7b | Qwen2.5-7B-Instruct | Q4_K_M | ollama, lm_studio, vllm, llamacpp, mlx |
| glm4:9b | GLM-4-9B-Chat | Q4_K_M | ollama, lm_studio, vllm |
| kimi-vl:a3b | Kimi-VL-A3B-Instruct | Q4_K_M | ollama, lm_studio |
| llama3.2:3b | Llama-3.2-3B-Instruct | Q4_K_M | ollama, lm_studio, vllm, llamacpp, mlx, gpt4all |
| mistral:7b | Mistral-7B-Instruct-v0.3 | Q4_K_M | ollama, lm_studio, vllm, llamacpp, gpt4all |

Source: `scripts/local_llm/models.json` and `backend/app/services/llm/runtime_registry.py:MODELS`. Every model maps to ≥1 runtime (tested in `backend/tests/test_local_llm_runtimes.py`).

## Hardware / quantization notes

- CPU/Apple Silicon: Q4_K_M and MLX 4-bit trade quality for RAM/latency; suitable for 8–16 GB.
- Benchmark: `scripts/local_llm/benchmark.py` measures latency/token count/fallback per runtime; requires local weights, not run in CI. Run: `python scripts/local_llm/benchmark.py` when a runtime is up. Output not committed.

## Offline fallback

If `health_probe(runtime)` fails (timeout 1.5s), the orchestrator never crashes — `ai_planner.py` falls back to `default_planner.baseline_draft` deterministically. Tested in `test_local_llm_runtimes.py::test_health_failure_does_not_crash_orchestrator`.

## Verify

```bash
ls scripts/local_llm/ # 8 files: README.md + 6 runtimes + models.json + benchmark.py
cat scripts/local_llm/models.json | jq
python -m unittest backend.tests.test_local_llm_runtimes -v
grep -rn "resolve_runtime\|health_probe" backend/app/services/llm/ --include="*.py"
```
