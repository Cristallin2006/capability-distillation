import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cdistill.py"


def run(*args):
    return subprocess.run([sys.executable, str(CLI), *args], cwd=ROOT, capture_output=True, text=True)


class BundleEstimateTests(unittest.TestCase):
    def test_exp_fixture_bundle_includes_required_references(self):
        result = run("bundle", "--config", str(ROOT / "examples/ctf-exp/adapter.yaml"), "--skill", "pwn-exploit", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"])
        self.assertIn("references/example-object-array-negative-index.md", data["required_references"])
        self.assertEqual([r["path"] for r in data["references"]], ["references/example-object-array-negative-index.md"])
        self.assertEqual(data["estimated_bytes"], data["entry"]["bytes"] + 1024 + 1024 + 128 + data["references"][0]["bytes"])

    def test_limit_enforced_and_invalid_ref_rejected(self):
        result = run("bundle", "--config", str(ROOT / "examples/ctf-exp/adapter.yaml"), "--skill", "pwn-exploit", "--limit", "500", "--json")
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertFalse(data["ok"])
        bad = run("bundle", "--config", str(ROOT / "examples/ctf-exp/adapter.yaml"), "--skill", "pwn-exploit", "--refs", "../escape.md")
        self.assertEqual(bad.returncode, 2)
        missing = run("bundle", "--config", str(ROOT / "examples/ctf-exp/adapter.yaml"), "--skill", "pwn-exploit", "--refs", "references/missing.md")
        self.assertEqual(missing.returncode, 2)

    def test_plain_bundle_entry_and_selected(self):
        result = run("bundle", "--config", str(ROOT / "examples/plain-skill/target/.capdist/adapter.yaml"),
                     "--refs", "references/idempotent-retry-boundary.md,references/rollout-evidence-checklist.md", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual([r["path"] for r in data["references"]], ["references/idempotent-retry-boundary.md", "references/rollout-evidence-checklist.md"])
        self.assertTrue(data["entry"]["path"].endswith("SKILL.md"))


if __name__ == "__main__":
    unittest.main()
