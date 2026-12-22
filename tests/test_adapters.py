import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from capdist.adapters import load_adapter, load_config  # noqa: E402
from capdist import yaml_subset  # noqa: E402


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="capdist-test-")
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)

    def copy_example(self, name):
        dst = self.tmp_path / name
        shutil.copytree(ROOT / "examples" / name, dst)
        return dst

    def test_plain_lint_eval_build(self):
        cfg = load_config(ROOT / "examples/plain-skill/target/.capdist/adapter.yaml")
        adapter = load_adapter(cfg)
        report = adapter.lint()
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["counts"]["cards"], 2)
        self.assertTrue(report["eval"]["summary"]["passed"])
        plan = adapter.build(apply=False)
        self.assertFalse(plan["applied"])
        self.assertEqual(len(plan["registry"]["cards"]), 2)
        self.assertFalse((ROOT / "examples/plain-skill/target/.capdist/registry.json").exists())

    def test_plain_build_apply_in_copy(self):
        dst = self.copy_example("plain-skill")
        cfg = load_config(dst / "target/.capdist/adapter.yaml")
        adapter = load_adapter(cfg)
        plan = adapter.build(apply=True)
        self.assertTrue(plan["applied"])
        registry_path = dst / "target/.capdist/registry.json"
        self.assertTrue(registry_path.is_file())
        data = json.loads(registry_path.read_text())
        self.assertEqual(data["schema"], "capdist.registry/v1")
        self.assertEqual({c["id"] for c in data["cards"]}, {"idempotent-retry-boundary", "rollout-evidence-checklist"})

    def test_plain_legacy_warns_strict_fails(self):
        target = self.tmp_path / "legacy-skill"
        (target / "references").mkdir(parents=True)
        (target / "SKILL.md").write_text("---\nname: legacy-skill\ndescription: Legacy skill for testing.\n---\n\n# Legacy\n\n[Ref](references/old-card.md)\n")
        (target / "references/old-card.md").write_text("# Old card\n\nSome content.\n")
        (target / ".capdist").mkdir()
        (target / ".capdist/adapter.yaml").write_text(yaml_subset.dumps({
            "schema": "capdist.adapter/v1", "profile": "plain-skill", "root": "..",
            "cards_dirs": ["references"], "skill_entry": "SKILL.md", "eval": ".capdist/evals.yaml",
        }) + "\n")
        cfg = load_config(target / ".capdist/adapter.yaml")
        adapter = load_adapter(cfg)
        report = adapter.lint()
        self.assertTrue(report["ok"])
        self.assertEqual(report["counts"]["legacy"], 1)
        self.assertTrue(any("legacy card" in w for w in report["warnings"]))
        strict = adapter.lint(strict=True)
        self.assertFalse(strict["ok"])

    def test_exp_fixture_lint_eval(self):
        cfg = load_config(ROOT / "examples/ctf-exp/adapter.yaml")
        adapter = load_adapter(cfg)
        report = adapter.lint()
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["counts"]["canonical"], 1)
        self.assertEqual(report["counts"]["legacy"], 0)
        self.assertEqual(report["target_plan"]["catalog_update"], [])
        self.assertTrue(report["eval"]["summary"]["passed"])
        self.assertEqual(report["eval"]["queries"][0]["rank"], 1)

    def test_exp_reconcile_apply_in_copy(self):
        dst = self.copy_example("ctf-exp")
        target = dst / "fixture-target"
        catalog_path = target / "plugins/analysis-memory/knowledge-catalog.json"
        manifest_path = target / "tools/install-manifest.json"
        catalog = json.loads(catalog_path.read_text())
        catalog["cards"] = []
        catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2))
        manifest_path.write_text("[]")
        cfg = load_config(dst / "adapter.yaml")
        adapter = load_adapter(cfg)
        report = adapter.lint()
        self.assertTrue(report["ok"])
        self.assertTrue(report["warnings"])
        self.assertEqual(len(report["target_plan"]["catalog_add"]), 1)
        self.assertEqual(len(report["target_plan"]["manifest_add"]), 1)
        dry = adapter.build(apply=False)
        self.assertFalse(dry["applied"])
        self.assertEqual(json.loads(catalog_path.read_text())["cards"], [])
        applied = adapter.build(apply=True)
        self.assertTrue(applied["applied"])
        new_catalog = json.loads(catalog_path.read_text())
        self.assertEqual(len(new_catalog["cards"]), 1)
        self.assertEqual(new_catalog["cards"][0]["id"], "example-object-array-negative-index")
        self.assertIn("skills/pwn-exploit/references/example-object-array-negative-index.md", json.loads(manifest_path.read_text()))
        self.assertTrue((target / ".capdist/registry.json").is_file())
        # After apply, target checks should be clean.
        clean = adapter.lint()
        self.assertEqual(clean["target_plan"]["catalog_add"], [])
        self.assertEqual(clean["target_plan"]["manifest_add"], [])

    def test_exp_legacy_without_sidecar(self):
        dst = self.copy_example("ctf-exp")
        shutil.rmtree(dst / "metadata")
        cfg = load_config(dst / "adapter.yaml")
        adapter = load_adapter(cfg)
        report = adapter.lint()
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["counts"]["legacy"], 1)
        self.assertEqual(report["counts"]["canonical"], 0)
        self.assertTrue(any("legacy cards" in w for w in report["warnings"]))
        self.assertFalse(adapter.lint(strict=True)["ok"])


if __name__ == "__main__":
    unittest.main()
