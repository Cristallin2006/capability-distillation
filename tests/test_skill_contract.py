import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from capdist import yaml_subset  # noqa: E402


class SkillContractTests(unittest.TestCase):
    def test_skill_entry_frontmatter_and_links(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        meta, body = yaml_subset.load_frontmatter(text)
        self.assertIsNotNone(meta)
        self.assertEqual(meta["name"], "capability-distillation")
        self.assertRegex(meta["name"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertTrue(meta["description"].strip())
        self.assertLessEqual(len(meta["description"]), 500)
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", body):
            if target.startswith(("http://", "https://", "#")):
                continue
            path = target.split("#", 1)[0]
            self.assertTrue((ROOT / path).is_file(), f"missing SKILL.md link target: {target}")

    def test_references_present(self):
        expected = {
            "workflow.md", "card-standard.md", "evidence-and-generalization.md", "retrieval-and-eval.md",
            "privacy-and-review.md", "lifecycle.md", "adapters.md", "anti-patterns.md",
        }
        actual = {p.name for p in (ROOT / "references").glob("*.md")}
        self.assertTrue(expected <= actual, f"missing references: {expected - actual}")

    def test_templates_and_schemas(self):
        for name in ("card-method.md", "card-reference.md", "card-checklist.md", "card-anti-pattern.md", "card-case.md", "source-record.yaml", "review-report.md", "adapter-plain-skill.yaml", "adapter-ctf-exp.yaml", "evals.yaml"):
            self.assertTrue((ROOT / "templates" / name).is_file(), name)
        for path in (ROOT / "schemas").glob("*.json"):
            json.loads(path.read_text())

    def test_public_examples_no_private_markers(self):
        pattern = re.compile(r"(?i)\b(?:flag|ctf|0ops)\{[^}\n]+\}|kore\.one|0ctf|session-[0-9a-f]{8}-")
        files = list((ROOT / "examples").rglob("*.md")) + list((ROOT / "examples").rglob("*.yaml"))
        for path in files:
            text = path.read_text(encoding="utf-8", errors="ignore")
            self.assertIsNone(pattern.search(text), f"private-looking marker in public example: {path}")


if __name__ == "__main__":
    unittest.main()
