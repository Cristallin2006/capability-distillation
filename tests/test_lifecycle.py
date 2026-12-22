import hashlib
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

from capdist import model, search, yaml_subset  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, str(CLI), *args], cwd=ROOT, capture_output=True, text=True)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="capdist-life-")
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)
        self.plain = self.tmp_path / "plain"
        shutil.copytree(ROOT / "examples/plain-skill", self.plain)
        self.plain_cfg = str(self.plain / "target/.capdist/adapter.yaml")
        self.exp = self.tmp_path / "exp"
        shutil.copytree(ROOT / "examples/ctf-exp", self.exp)
        self.exp_cfg = str(self.exp / "adapter.yaml")

    def test_draft_tolerance_and_activation_validation(self):
        card = model.Card(
            metadata={
                "schema": model.CARD_SCHEMA, "id": "draft-card", "type": "method", "title": "Draft",
                "delivery": ["injectable"], "signals": ["trigger"], "anti_signals": ["not this"],
                "status": "draft", "last_reviewed": "2026-12-22", "aliases": ["draft"],
            },
            body="# Draft\n\n## When to use\n\n" + ("detail " * 60),
            path=Path("/tmp/draft-card.md"), relpath="draft-card.md",
        )
        errors, warnings = model.validate_card(card, {})
        self.assertEqual(errors, [])
        self.assertTrue(any("draft" in w for w in warnings))
        active = model.Card(metadata={**card.metadata, "status": "active"}, body=card.body, path=card.path, relpath=card.relpath)
        errors_active, _ = model.validate_card(active, {})
        self.assertTrue(any("method requires" in e for e in errors_active))
        strict_errors, _ = model.validate_card(card, {}, strict=True)
        self.assertTrue(strict_errors)

    def test_review_dates_warnings(self):
        meta = {
            "schema": model.CARD_SCHEMA, "id": "review-card", "type": "reference", "title": "Review",
            "delivery": ["reference"], "signals": ["s"], "failure_boundaries": ["f"],
            "status": "active", "last_reviewed": "2024-01-01", "review_after": "2025-01-01",
        }
        card = model.Card(metadata=meta, body="# Review\n\nBody.\n", path=Path("/tmp/r.md"), relpath="r.md")
        _, warnings = model.validate_card(card, {"review_interval_days": 180})
        self.assertTrue(any("review overdue" in w for w in warnings))
        self.assertTrue(any("review interval exceeded" in w for w in warnings))

    def test_eval_excludes_non_active_unless_configured(self):
        cards = []
        for cid, status in (("active-card", "active"), ("draft-card", "draft"), ("recheck-card", "needs_recheck")):
            meta = {
                "schema": model.CARD_SCHEMA, "id": cid, "type": "reference", "title": "shared signal " + cid,
                "delivery": ["reference"], "signals": ["shared signal unique-token"], "failure_boundaries": ["f"],
                "status": status, "last_reviewed": "2026-12-22",
            }
            cards.append(model.Card(metadata=meta, body="", path=Path(f"/tmp/{cid}.md"), relpath=f"{cid}.md"))
        eval_data = {
            "schema": model.EVAL_SCHEMA, "top_k": 5, "min_score": 0.0,
            "queries": [{"id": "q", "kind": "positive", "query": "shared signal unique-token", "expect": ["active-card"]}],
        }
        report = search.run_eval(cards, eval_data)
        self.assertEqual(report["eligible_cards"], 1)
        self.assertTrue(report["summary"]["passed"])
        eval_data["statuses"] = ["active", "needs_recheck"]
        report2 = search.run_eval(cards, eval_data)
        self.assertEqual(report2["eligible_cards"], 2)
        self.assertEqual([r["id"] for r in report2["queries"][0]["results"]][:2], ["active-card", "recheck-card"])

    def test_cli_status_transitions_and_validation(self):
        # Activation of a fresh draft fails (missing required method metadata).
        new = run("new", "--config", self.plain_cfg, "--type", "method", "--id", "fresh-draft", "--title", "Fresh draft", "--apply", "--json")
        self.assertEqual(new.returncode, 0, new.stderr)
        activate = run("status", "--config", self.plain_cfg, "--id", "fresh-draft", "--set", "active", "--apply", "--json")
        self.assertEqual(activate.returncode, 2)
        self.assertIn("cannot activate", activate.stderr)
        # needs_recheck requires a reason; dry-run does not write.
        no_reason = run("status", "--config", self.plain_cfg, "--id", "idempotent-retry-boundary", "--set", "needs_recheck")
        self.assertEqual(no_reason.returncode, 2)
        dry = run("status", "--config", self.plain_cfg, "--id", "idempotent-retry-boundary", "--set", "needs_recheck", "--reason", "queue semantics changed", "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        card_path = self.plain / "target/references/idempotent-retry-boundary.md"
        self.assertIn("status: active", card_path.read_text())
        applied = run("status", "--config", self.plain_cfg, "--id", "idempotent-retry-boundary", "--set", "needs_recheck", "--reason", "queue semantics changed", "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        text = card_path.read_text()
        self.assertIn("status: needs_recheck", text)
        self.assertIn("lifecycle_note: queue semantics changed", text)
        # Deactivated card is excluded from eval, so lint reports an eval failure.
        lint = run("lint", "--config", self.plain_cfg, "--json")
        self.assertEqual(lint.returncode, 1)
        data = json.loads(lint.stdout)
        self.assertEqual(data["counts"]["needs_recheck"], 1)
        self.assertEqual(data["counts"]["active"], 1)  # checklist; idempotent card is needs_recheck
        # Reactivate with a reason; eval passes again.
        back = run("status", "--config", self.plain_cfg, "--id", "idempotent-retry-boundary", "--set", "active", "--apply", "--json")
        self.assertEqual(back.returncode, 0, back.stderr)
        lint2 = run("lint", "--config", self.plain_cfg, "--json")
        self.assertEqual(lint2.returncode, 0, lint2.stdout + lint2.stderr)
        # unknown replacement rejected
        bad = run("status", "--config", self.plain_cfg, "--id", "rollout-evidence-checklist", "--set", "superseded", "--replacement", "missing-card", "--reason", "x", "--apply")
        self.assertEqual(bad.returncode, 2)

    def test_cli_migrate_legacy_exp(self):
        shutil.rmtree(self.exp / "metadata")
        dry = run("migrate", "--config", self.exp_cfg, "--all-legacy", "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        data = json.loads(dry.stdout)
        self.assertEqual(len(data["migrated"]), 1)
        self.assertFalse((self.exp / "metadata").exists())
        applied = run("migrate", "--config", self.exp_cfg, "--all-legacy", "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        sidecar = self.exp / "metadata/example-object-array-negative-index.yaml"
        self.assertTrue(sidecar.is_file())
        meta = yaml_subset.loads(sidecar.read_text())
        self.assertEqual(meta["status"], "draft")
        self.assertEqual(meta["file"], "skills/pwn-exploit/references/example-object-array-negative-index.md")
        lint = run("lint", "--config", self.exp_cfg, "--no-eval", "--json")
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)
        report = json.loads(lint.stdout)
        self.assertEqual(report["counts"]["draft"], 1)
        self.assertEqual(report["counts"]["canonical"], 1)
        self.assertEqual(len(report["target_plan"]["non_active"]), 1)

    def test_cli_install(self):
        skills_root = self.tmp_path / "dsh-skills"
        dry = run("install", "--skills-root", str(skills_root), "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse((skills_root / "capability-distillation").exists())
        applied = run("install", "--skills-root", str(skills_root), "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        dest = skills_root / "capability-distillation"
        self.assertTrue(dest.is_symlink())
        self.assertEqual(dest.resolve(), ROOT.resolve())
        self.assertTrue((dest / "SKILL.md").is_file())
        again = run("install", "--skills-root", str(skills_root), "--apply", "--json")
        self.assertEqual(again.returncode, 0)
        self.assertEqual(json.loads(again.stdout)["state"], "already-installed")
        conflict_root = self.tmp_path / "dsh-conflict"
        (conflict_root / "capability-distillation").mkdir(parents=True)
        (conflict_root / "capability-distillation/SKILL.md").write_text("other")
        conflict = run("install", "--skills-root", str(conflict_root), "--apply")
        self.assertEqual(conflict.returncode, 2)
        forced = run("install", "--skills-root", str(conflict_root), "--apply", "--force", "--json")
        self.assertEqual(forced.returncode, 0, forced.stderr)
        self.assertTrue((conflict_root / "capability-distillation").is_symlink())

    def test_run_commands_and_catalog_hash(self):
        cfg_path = self.exp / "adapter.yaml"
        data = yaml_subset.loads(cfg_path.read_text())
        data["commands"] = {
            "build": [sys.executable, "-c", "print('BUILD_OK')"],
            "tests": [sys.executable, "-c", "print('TESTS_OK')"],
        }
        cfg_path.write_text(yaml_subset.dumps(data) + "\n")
        dry = run("build", "--config", str(cfg_path), "--run-commands", "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        dry_data = json.loads(dry.stdout)
        self.assertFalse(dry_data["applied"])
        self.assertEqual(len(dry_data["planned_commands"]), 2)
        self.assertEqual(dry_data["command_results"], [])
        applied = run("build", "--config", str(cfg_path), "--apply", "--run-commands", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        out = json.loads(applied.stdout)
        self.assertTrue(out["applied"])
        self.assertEqual([(c["step"], c["returncode"]) for c in out["command_results"]], [("build", 0), ("tests", 0)])
        self.assertEqual(out["post_command_catalog_hash"], hashlib.sha256((self.exp / "fixture-target/method-library/method-index.json").read_bytes()).hexdigest())
        # Failing target command must fail the build.
        data["commands"]["build"] = [sys.executable, "-c", "import sys; sys.exit(3)"]
        cfg_path.write_text(yaml_subset.dumps(data) + "\n")
        failed = run("build", "--config", str(cfg_path), "--apply", "--run-commands", "--json")
        self.assertEqual(failed.returncode, 1)
        out = json.loads(failed.stdout)
        self.assertEqual(out["command_results"][0]["returncode"], 3)
        # Catalog hash expected match/mismatch.
        index_path = self.exp / "fixture-target/method-library/method-index.json"
        digest = hashlib.sha256(index_path.read_bytes()).hexdigest()
        data["expected_catalog_hash"] = digest
        data["commands"] = {"build": [sys.executable, "tools/build_method_library.py"]}
        cfg_path.write_text(yaml_subset.dumps(data) + "\n")
        match = run("lint", "--config", str(cfg_path), "--json")
        self.assertEqual(match.returncode, 0, match.stdout + match.stderr)
        data["expected_catalog_hash"] = "deadbeef"
        cfg_path.write_text(yaml_subset.dumps(data) + "\n")
        mismatch = run("lint", "--config", str(cfg_path), "--json")
        self.assertEqual(mismatch.returncode, 0)
        warns = json.loads(mismatch.stdout)["warnings"]
        self.assertTrue(any("catalog_hash mismatch" in w for w in warns))
        inspect = run("inspect", "--config", str(cfg_path), "--json")
        info = json.loads(inspect.stdout)
        self.assertEqual(info["expected_catalog_hash_match"], False)
        self.assertEqual(info["catalog_hash"], digest)
