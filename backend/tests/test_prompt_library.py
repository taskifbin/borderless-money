"""Prompt library integrity tests — no duplication drift, real content, safety guards.

Validates:
- Required files exist under prompts/
- JSON schema parses and has expected statuses
- Planner prompt contains required rules (sum 100, Household, Emergency, JSON only)
- Backend copy (planner_prompt.txt) exists and matches canonical prompts/planner/v1.system.txt
- Loader in ai_planner.py prefers prompts/planner/v1.system.txt
- Safety prompt does not contain forbidden phrases (diagnose, check up on)
- All v1.system.txt files are real content (>100 chars, not dummy)
"""
import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = REPO_ROOT / "prompts"
PLANNER_CANONICAL = PROMPTS_DIR / "planner" / "v1.system.txt"
PLANNER_LEGACY = REPO_ROOT / "backend" / "app" / "services" / "planning" / "planner_prompt.txt"
EXPLAINER = PROMPTS_DIR / "explainer" / "v1.system.txt"
RAG = PROMPTS_DIR / "rag" / "v1.system.txt"
SAFETY = PROMPTS_DIR / "safety" / "v1.system.txt"
README = PROMPTS_DIR / "README.md"
SCHEMA = PROMPTS_DIR / "planner" / "schema.json"

FORBIDDEN_PHRASES = ["diagnose", "check up on"]


class TestPromptLibraryFilesExist(unittest.TestCase):
    def test_required_files_exist(self):
        for p in [README, PLANNER_CANONICAL, SCHEMA, EXPLAINER, RAG, SAFETY]:
            self.assertTrue(p.exists(), f"missing required file: {p.relative_to(REPO_ROOT)}")
            self.assertGreater(p.stat().st_size, 10, f"file empty: {p}")

    def test_schema_parses_and_has_four_statuses(self):
        data = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertIn("oneOf", data)
        statuses = set()
        for branch in data["oneOf"]:
            props = branch.get("properties", {})
            status = props.get("status", {}).get("const")
            if status:
                statuses.add(status)
        self.assertEqual(statuses, {"draft_ready", "needs_clarification", "rejected", "infeasible"})

    def test_planner_prompt_contains_required_rules(self):
        text = PLANNER_CANONICAL.read_text(encoding="utf-8")
        # Required rules per task spec
        self.assertIn("Household Expenses", text, "planner must require Household Expenses")
        self.assertIn("Emergency Fund", text, "planner must require Emergency Fund")
        # Sum to 100 rule — check both phrasing variants
        self.assertTrue(
            "sum must be exactly 100" in text.lower() or "sum" in text.lower() and "100" in text,
            "planner must state sum to 100",
        )
        self.assertIn("Output JSON only", text)
        # Floors
        self.assertIn("30%", text)
        self.assertIn("5%", text)

    def test_no_duplication_drift(self):
        # Both canonical and legacy must exist
        self.assertTrue(PLANNER_CANONICAL.exists(), "canonical prompts/planner/v1.system.txt missing")
        self.assertTrue(PLANNER_LEGACY.exists(), "legacy backend/app/services/planning/planner_prompt.txt missing")
        canonical = PLANNER_CANONICAL.read_text(encoding="utf-8")
        legacy = PLANNER_LEGACY.read_text(encoding="utf-8")
        # They must be identical (or at least legacy is not stale) — canonical is source of truth
        self.assertEqual(canonical.strip(), legacy.strip(),
                         "drift detected: prompts/planner/v1.system.txt != backend/app/services/planning/planner_prompt.txt — keep them synced")

    def test_loader_prefers_prompts_path(self):
        loader = (REPO_ROOT / "backend" / "app" / "services" / "planning" / "ai_planner.py").read_text(encoding="utf-8")
        self.assertIn("prompts/planner/v1.system.txt", loader,
                      "ai_planner.py must load prompts/planner/v1.system.txt (canonical) — drift prevention")
        self.assertIn("PROMPT_CANDIDATES", loader)

    def test_forbidden_phrases_absent_in_safety(self):
        text = SAFETY.read_text(encoding="utf-8").lower()
        for phrase in FORBIDDEN_PHRASES:
            self.assertNotIn(phrase.lower(), text,
                             f"safety prompt must not contain forbidden phrase: {phrase!r}")

    def test_forbidden_phrases_absent_in_all_prompts(self):
        for p in [PLANNER_CANONICAL, EXPLAINER, RAG, SAFETY]:
            text = p.read_text(encoding="utf-8").lower()
            for phrase in FORBIDDEN_PHRASES:
                self.assertNotIn(phrase.lower(), text,
                                 f"{p.relative_to(REPO_ROOT)} must not contain forbidden phrase: {phrase!r}")

    def test_v1_system_txt_are_real_not_dummy(self):
        for p in [PLANNER_CANONICAL, EXPLAINER, RAG, SAFETY]:
            text = p.read_text(encoding="utf-8")
            self.assertGreater(len(text.strip()), 100, f"{p} looks like dummy (too short)")
            # Detect obvious dummy markers
            lower = text.lower()
            self.assertNotIn("lorem ipsum", lower)
            self.assertNotIn("todo", lower.split())
            # Must contain some real domain terms
        # Explainer must mention number guard
        self.assertIn("number", EXPLAINER.read_text(encoding="utf-8").lower())
        # RAG must mention corpus/source/citation
        rag_text = RAG.read_text(encoding="utf-8").lower()
        self.assertTrue("source" in rag_text or "citation" in rag_text or "corpus" in rag_text)
        # Safety must mention disclaimer or guardrail
        safety_text = SAFETY.read_text(encoding="utf-8").lower()
        self.assertTrue("disclaimer" in safety_text or "guardrail" in safety_text or "safety" in safety_text)

    def test_readme_documents_required_sections(self):
        text = README.read_text(encoding="utf-8")
        for keyword in ["planner", "explainer", "rag", "safety", "schema", "Where loaded", "Code references"]:
            self.assertIn(keyword.lower(), text.lower(), f"README missing section keyword: {keyword}")

    def test_planner_prompt_has_bilingual_and_construction_rule(self):
        text = PLANNER_CANONICAL.read_text(encoding="utf-8")
        self.assertIn("name_en", text)
        self.assertIn("name_bn", text)
        self.assertIn("Construction", text)
        self.assertIn("Debt Repayment", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
