"""Tiny prompt eval: latency / token count / fallback check. Requires local weights not needed in CI."""
import time, json, urllib.request, os
from pathlib import Path

MODELS_JSON = Path(__file__).with_name("models.json")
PROMPT = "Extract remittance intent as JSON: {\"corridor\":\"...\",\"amount\":1000,\"currency\":\"AED\"} Transcript: Send 1000 dirhams to bKash"

def call_runtime(base_url, model):
    url = base_url.rstrip("/") + "/chat/completions"
    data = json.dumps({"model": model, "messages": [{"role":"user","content": PROMPT}], "temperature": 0}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json"})
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            body = json.loads(resp.read().decode())
            latency = time.time() - start
            text = body["choices"][0]["message"]["content"]
            return {"ok": True, "latency": latency, "tokens": len(text.split()), "text": text[:120]}
    except Exception as e:
        return {"ok": False, "error": str(e), "latency": time.time()-start}

if __name__ == "__main__":
    print("xPay local LLM benchmark — not run in CI, requires local weights")
    # Example: check Ollama
    print(call_runtime("http://localhost:11434/v1", "llama3.2:3b"))
    # Full matrix would iterate models.json runtimes
