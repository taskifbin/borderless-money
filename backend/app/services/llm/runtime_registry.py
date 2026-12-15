"""Deterministic registry for 6 local LLM runtimes and 6 models.

Runtimes are OpenAI-compatible HTTP endpoints. All resolution is deterministic;
health_probe uses short timeout and never crashes the orchestrator.
"""

import os
import urllib.request
import json

# 6 runtimes — default ports per vendor docs
RUNTIMES = {
    "ollama": {
        "name": "ollama",
        "label": "Ollama",
        "base_url": os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        "env_override": "OLLAMA_BASE_URL",
        "default_model": "llama3.2:3b",
    },
    "lm_studio": {
        "name": "lm_studio",
        "label": "LM Studio",
        "base_url": "http://localhost:1234/v1",
        "env_override": None,
        "default_model": "qwen2.5:7b",
    },
    "vllm": {
        "name": "vllm",
        "label": "vLLM",
        "base_url": "http://localhost:8000/v1",
        "env_override": None,
        "default_model": "qwen2.5:7b",
    },
    "llamacpp": {
        "name": "llamacpp",
        "label": "llama.cpp",
        "base_url": "http://localhost:8080/v1",
        "env_override": None,
        "default_model": "mistral:7b",
    },
    "mlx": {
        "name": "mlx",
        "label": "Apple MLX",
        "base_url": "http://localhost:8081/v1",
        "env_override": None,
        "default_model": "llama3.2:3b",
    },
    "gpt4all": {
        "name": "gpt4all",
        "label": "GPT4All",
        "base_url": "http://localhost:4891/v1",
        "env_override": None,
        "default_model": "mistral:7b",
    },
}

# 6 models — quantization and compatibility
MODELS = {
    "deepseek-r1:7b": {
        "id": "deepseek-r1:7b",
        "family": "DeepSeek-R1-Distill-Qwen-7B",
        "quantization": "Q4_K_M",
        "compatible_runtimes": ["ollama", "lm_studio", "vllm", "llamacpp"],
    },
    "qwen2.5:7b": {
        "id": "qwen2.5:7b",
        "family": "Qwen2.5-7B-Instruct",
        "quantization": "Q4_K_M",
        "compatible_runtimes": ["ollama", "lm_studio", "vllm", "llamacpp", "mlx"],
    },
    "glm4:9b": {
        "id": "glm4:9b",
        "family": "GLM-4-9B-Chat",
        "quantization": "Q4_K_M",
        "compatible_runtimes": ["ollama", "lm_studio", "vllm"],
    },
    "kimi-vl:a3b": {
        "id": "kimi-vl:a3b",
        "family": "Kimi-VL-A3B-Instruct",
        "quantization": "Q4_K_M",
        "compatible_runtimes": ["ollama", "lm_studio"],
    },
    "llama3.2:3b": {
        "id": "llama3.2:3b",
        "family": "Llama-3.2-3B-Instruct",
        "quantization": "Q4_K_M",
        "compatible_runtimes": ["ollama", "lm_studio", "vllm", "llamacpp", "mlx", "gpt4all"],
    },
    "mistral:7b": {
        "id": "mistral:7b",
        "family": "Mistral-7B-Instruct-v0.3",
        "quantization": "Q4_K_M",
        "compatible_runtimes": ["ollama", "lm_studio", "vllm", "llamacpp", "gpt4all"],
    },
}

def resolve_runtime(name: str) -> dict:
    """Resolve runtime config by name. Unknown falls back to ollama."""
    key = (name or "").lower().strip().replace("-", "_")
    # aliases
    aliases = {
        "lmstudio": "lm_studio",
        "lm-studio": "lm_studio",
        "llama_cpp": "llamacpp",
        "llama.cpp": "llamacpp",
        "apple_mlx": "mlx",
        "gpt4_all": "gpt4all",
    }
    key = aliases.get(key, key)
    if key in RUNTIMES:
        cfg = dict(RUNTIMES[key])
        # Env override for ollama
        if key == "ollama":
            cfg["base_url"] = os.environ.get("OLLAMA_BASE_URL", os.environ.get("XPAY_LLM_BASE_URL", cfg["base_url"]))
            # Also respect XPAY_LLM_BASE_URL if set and ollama is default
            if os.environ.get("XPAY_LLM_BASE_URL"):
                cfg["base_url"] = os.environ["XPAY_LLM_BASE_URL"]
        return cfg
    # fallback
    return dict(RUNTIMES["ollama"])

def health_probe(runtime: str | dict, timeout: float = 1.5) -> bool:
    """Quick health check — never raises, returns False on any failure."""
    try:
        if isinstance(runtime, str) and "://" in runtime:
            base = runtime.strip().rstrip("/")
            url = base + "/models"
        else:
            cfg = runtime if isinstance(runtime, dict) else resolve_runtime(runtime)
            url = cfg.get("base_url", "").rstrip("/") + "/models"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False

def list_runtimes() -> list[dict]:
    return [dict(v) for v in RUNTIMES.values()]

def list_models() -> list[dict]:
    return [dict(v) for v in MODELS.values()]

def get_model(model_id: str) -> dict | None:
    return MODELS.get(model_id)
