import unittest

class TestLocalLLMRuntimes(unittest.TestCase):
    def test_six_runtimes_registered(self):
        from app.services.llm.runtime_registry import RUNTIMES, list_runtimes
        self.assertEqual(len(RUNTIMES), 6)
        self.assertEqual(len(list_runtimes()), 6)
        expected_ports = {
            "ollama": "11434",
            "lm_studio": "1234",
            "vllm": "8000",
            "llamacpp": "8080",
            "mlx": "8081",
            "gpt4all": "4891",
        }
        for name, port in expected_ports.items():
            self.assertIn(name, RUNTIMES)
            self.assertIn(port, RUNTIMES[name]["base_url"])

    def test_six_models_registered(self):
        from app.services.llm.runtime_registry import MODELS
        self.assertEqual(len(MODELS), 6)
        for mid in ["deepseek-r1:7b", "qwen2.5:7b", "glm4:9b", "kimi-vl:a3b", "llama3.2:3b", "mistral:7b"]:
            self.assertIn(mid, MODELS)

    def test_every_model_maps_to_compatible_runtime(self):
        from app.services.llm.runtime_registry import MODELS, RUNTIMES
        for mid, meta in MODELS.items():
            self.assertIn("compatible_runtimes", meta)
            self.assertGreaterEqual(len(meta["compatible_runtimes"]), 1, f"{mid} has no runtime")
            for rt in meta["compatible_runtimes"]:
                self.assertIn(rt, RUNTIMES, f"{mid} maps to unknown {rt}")

    def test_unknown_runtime_falls_back_to_ollama(self):
        from app.services.llm.runtime_registry import resolve_runtime, RUNTIMES
        cfg = resolve_runtime("unknown_runtime_xyz")
        self.assertEqual(cfg["name"], "ollama")
        self.assertEqual(cfg["base_url"], RUNTIMES["ollama"]["base_url"])

    def test_health_failure_does_not_crash_orchestrator(self):
        from app.services.llm.runtime_registry import health_probe
        # Non-routable address should return False, not raise
        result = health_probe("http://127.0.0.1:59999/v1", timeout=0.2)
        self.assertIs(result, False)
        # Also test dict form
        result2 = health_probe({"base_url": "http://127.0.0.1:59999/v1"}, timeout=0.2)
        self.assertIs(result2, False)
        # Orchestrator fallback: ai_planner draft should still succeed deterministically when llm offline
        from app.services.planning.default_planner import baseline_draft
        out = baseline_draft("I send 50000 taka, my son class 8")
        self.assertIn(out["status"], ("draft_ready", "needs_clarification", "infeasible"))

if __name__ == "__main__":
    unittest.main()
