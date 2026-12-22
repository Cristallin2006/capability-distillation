import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cdistill.py"
sys.path.insert(0, str(ROOT / "scripts"))

from capdist import yaml_subset  # noqa: E402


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
        self.assertEqual(data["host_limit_bytes"], 131072)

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

    def test_exp_catalog_writer_preserves_compact_target_format(self):
        with tempfile.TemporaryDirectory(prefix="capdist-catalog-") as tmp:
            target = Path(tmp) / "exp"
            shutil.copytree(ROOT / "examples/ctf-exp", target)
            catalog_path = target / "fixture-target/plugins/analysis-memory/knowledge-catalog.json"
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            # Remove the fixture card so build must add it back and rewrite the catalog.
            catalog["cards"] = [c for c in catalog["cards"] if c.get("id") != "example-object-array-negative-index"]
            lines = ["{", '  "version":1,', '  "cards":[']
            for i, card in enumerate(catalog["cards"]):
                line = "    " + json.dumps(card, ensure_ascii=False, separators=(",", ":"))
                lines.append(line + ("," if i < len(catalog["cards"]) - 1 else ""))
            lines += ["  ]", "}"]
            catalog_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            result = run("build", "--config", str(target / "adapter.yaml"), "--apply", "--json")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            text = catalog_path.read_text(encoding="utf-8")
            self.assertIn('  "version":1,\n  "cards":[\n', text)
            card_lines = [line for line in text.splitlines() if line.strip().startswith('{"id"')]
            self.assertTrue(card_lines)
            self.assertTrue(all(line.startswith("    {") and '": ' not in line for line in card_lines))
            self.assertTrue(any("example-object-array-negative-index" in line for line in card_lines))
            # Catalog updates must replace tags (not only append), so stale aliases/tags do
            # not linger after sidecar metadata is tightened.
            sidecar = target / "metadata/example-object-array-negative-index.yaml"
            meta = yaml_subset.loads(sidecar.read_text(encoding="utf-8"))
            meta["tags"] = ["pwn", "fresh-tag"]
            sidecar.write_text(yaml_subset.dumps(meta) + "\n", encoding="utf-8")
            rebuild = run("build", "--config", str(target / "adapter.yaml"), "--apply", "--json")
            self.assertEqual(rebuild.returncode, 0, rebuild.stderr + rebuild.stdout)
            updated = json.loads(catalog_path.read_text(encoding="utf-8"))
            entry = next(c for c in updated["cards"] if c["id"] == "example-object-array-negative-index")
            self.assertEqual(entry["tags"], ["pwn", "fresh-tag"])


if __name__ == "__main__":
    unittest.main()
