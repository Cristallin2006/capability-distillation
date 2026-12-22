import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cdistill.py"


def run(*args, cwd=None):
    return subprocess.run([sys.executable, str(CLI), *args], cwd=cwd or ROOT, capture_output=True, text=True)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="capdist-cli-")
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)

    def test_version(self):
        result = run("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn("cdistill", result.stdout)

    def test_lint_and_eval_plain_json(self):
        config = str(ROOT / "examples/plain-skill/target/.capdist/adapter.yaml")
        result = run("lint", "--config", config, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["counts"]["cards"], 2)
        result = run("eval", "--config", config, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["summary"]["passed"])

    def test_lint_exp_json(self):
        result = run("lint", "--config", str(ROOT / "examples/ctf-exp/adapter.yaml"), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["counts"]["canonical"], 1)

    def test_review_report(self):
        out = self.tmp_path / "review.md"
        result = run("review", "--config", str(ROOT / "examples/ctf-exp/adapter.yaml"), "--out", str(out))
        self.assertEqual(result.returncode, 0, result.stderr)
        text = out.read_text()
        self.assertIn("Capability distillation review", text)
        self.assertIn("Review checklist", text)

    def test_init_and_new_plain(self):
        target = self.tmp_path / "skill"
        (target / "references").mkdir(parents=True)
        (target / "SKILL.md").write_text("---\nname: cli-test-skill\ndescription: A test skill.\n---\n\n# Test\n")
        result = run("init", "--root", str(target), "--profile", "plain-skill", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        first = json.loads(result.stdout)
        self.assertTrue(Path(first["path"]).is_file())
        # existing config requires --force
        again = run("init", "--root", str(target), "--profile", "plain-skill")
        self.assertEqual(again.returncode, 2)
        cfg = str(target / ".capdist/adapter.yaml")
        dry = run("new", "--config", cfg, "--type", "method", "--id", "demo-card", "--title", "Demo", "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse((target / "references/demo-card.md").exists())
        applied = run("new", "--config", cfg, "--type", "method", "--id", "demo-card", "--title", "Demo", "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        card = target / "references/demo-card.md"
        self.assertTrue(card.is_file())
        self.assertIn("schema: capdist.card/v1", card.read_text())

    def test_new_exp_sidecar_dry_run(self):
        config = str(ROOT / "examples/ctf-exp/adapter.yaml")
        result = run("new", "--config", config, "--type", "method", "--id", "demo-exp", "--title", "Demo exp", "--skill", "pwn-exploit", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["files"]), 2)
        self.assertTrue(all(item["action"] == "dry-run" for item in data["files"]))
        # Ensure no fixture files were written.
        self.assertFalse((ROOT / "examples/ctf-exp/fixture-target/skills/pwn-exploit/references/demo-exp.md").exists())

    def test_bad_config_exit_code(self):
        result = run("lint", "--config", str(self.tmp_path / "missing.yaml"))
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
