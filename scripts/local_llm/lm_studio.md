# LM Studio — OpenAI-compatible server on :1234

1. Install LM Studio (https://lmstudio.ai)
2. Download models matching `models.json`:
   - DeepSeek-R1-Distill-Qwen-7B Q4_K_M
   - Qwen2.5-7B-Instruct Q4_K_M
   - GLM-4-9B-Chat Q4_K_M
   - Kimi-VL-A3B-Instruct Q4_K_M
   - Llama-3.2-3B-Instruct Q4_K_M
   - Mistral-7B-Instruct-v0.3 Q4_K_M
3. Load config `lm_studio.config.json` (port 1234, cors true)
4. Start server: LM Studio → Local Server → Start (port 1234)
5. Verify: `curl -s http://localhost:1234/v1/models | jq`
6. Point xPay: `XPAY_LLM_BASE_URL=http://localhost:1234/v1 XPAY_LLM_MODEL=qwen2.5:7b`

See `lm_studio.config.json` for exact server options.
