"""Opt-in integration check against a real DSH-CTF-Mode-Exp checkout.

Run with:
  CAPDIST_REAL_EXP=/root/src/DSH-CTF-Mode-Exp python3 -m unittest tests.test_real_exp -v
"""

import json
import os
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from capdist.adapters import load_adapter, load_config  # noqa: E402
from capdist import yaml_subset  # noqa: E402

EXP = os.environ.get("CAPDIST_REAL_EXP")


@unittest.skipUnless(EXP and Path(EXP).is_dir(), "CAPDIST_REAL_EXP not set to a method-library checkout")
class RealExpIntegrationTests(unittest.TestCase):
    def test_read_only_adapter_on_real_exp(self):
        exp = Path(EXP).resolve()
        target_id = "pwn-exploit/references/object-array-negative-index"
        index = json.loads((exp / "method-library/method-index.json").read_text())
        methods = {m["id"]: m for m in index["methods"]}
        if target_id not in methods:
            self.skipTest(f"{target_id} not present in {exp}")
        catalog = json.loads((exp / "plugins/analysis-memory/knowledge-catalog.json").read_text())
        entry = None
        for item in catalog["cards"]:
            if item.get("skill") == "pwn-exploit" and item.get("reference") == "references/object-array-negative-index.md":
                entry = item
                break
        if entry is None:
            self.skipTest("target card missing from catalog")
        method = methods[target_id]
        with tempfile.TemporaryDirectory(prefix="capdist-real-") as td:
            tmp = Path(td)
            meta_dir = tmp / "metadata"
            meta_dir.mkdir()
            sidecar = {
                "schema": "capdist.card/v1",
                "id": entry["id"],
                "type": "method",
                "title": entry["title"],
                "domain": ["pwn"],
                "delivery": ["injectable"],
                "maturity": "L3",
                "evidence_level": "E2",
                "scope": ["verified-local", "host-only"],
                "signals": entry.get("signals", []),
                "anti_signals": ["数组访问有严格上界检查，计数始终无符号且已校验"],
                "aliases": entry.get("aliases", []),
                "preconditions": entry.get("preconditions", []),
                "verification": ["直接控制返回地址得到可识别 EIP 标记；类型负对照不再执行命令"],
                "failure_boundaries": entry.get("failure_boundaries", []),
                "counterexamples": entry.get("counterexamples", []),
                "related": [],
                "source_refs": ["src-real-exp-check"],
                "status": "active",
                "last_reviewed": "2026-12-22",
                "recheck_when": ["目标方法库构建器或卡片内容变化时"],
                "tags": entry.get("tags", []),
                "file": method["path"],
                "skill": method["skill"],
                "reference": method["reference"],
            }
            (meta_dir / f"{entry['id']}.yaml").write_text(yaml_subset.dumps(sidecar) + "\n")
            (tmp / "ledger.yaml").write_text("sources:\n  - id: src-real-exp-check\n    kind: session\n    visibility: private\n")
            (tmp / "evals.yaml").write_text(yaml_subset.dumps({
                "schema": "capdist.eval/v1", "top_k": 3, "min_score": 1.0,
                "thresholds": {"positive_hit_rate": 1.0, "max_negative_fp": 0},
                "queries": [
                    {"id": "positive", "kind": "positive", "query": "固定字段数组越界 有符号计数 负索引 回调帧 类型驱动写", "expect": [entry["id"]]},
                    {"id": "negative", "kind": "negative", "query": "RISC-V Keystone enclave edgecall OCALL host runner", "forbid": [entry["id"]]},
                ],
            }) + "\n")
            config = {
                "schema": "capdist.adapter/v1", "profile": "ctf-exp", "root": str(exp),
                "sidecar_dir": str(meta_dir), "eval": str(tmp / "evals.yaml"),
                "private_ledger": str(tmp / "ledger.yaml"),
                "outputs": {"registry": str(tmp / "registry.json")},
                "catalog": "plugins/analysis-memory/knowledge-catalog.json",
                "manifest": "tools/install-manifest.json",
                "method_index": "method-library/method-index.json",
                "expected_catalog_hash": hashlib.sha256((exp / "method-library/method-index.json").read_bytes()).hexdigest(),
            }
            cfg_path = tmp / "adapter.yaml"
            cfg_path.write_text(yaml_subset.dumps(config) + "\n")
            adapter = load_adapter(load_config(cfg_path))
            report = adapter.lint()
            self.assertTrue(report["ok"], report["errors"])
            self.assertGreaterEqual(report["counts"]["cards"], 200)
            self.assertEqual(report["counts"]["canonical"], 1)
            self.assertEqual(report["counts"]["legacy"], report["counts"]["cards"] - 1)
            plan = report["target_plan"]
            self.assertEqual(plan["catalog_add"], [])
            self.assertEqual([x["id"] for x in plan["catalog_update"]], [entry["id"]])
            self.assertEqual(plan["catalog_update"][0].get("evidence_level"), "E2")
            self.assertEqual(plan["manifest_add"], [])
            self.assertEqual(plan["index_missing"], [])
            self.assertTrue(report["eval"]["summary"]["passed"])
            self.assertFalse(any("catalog_hash mismatch" in w for w in report["warnings"]))
            dry = adapter.build(apply=False)
            self.assertFalse(dry["applied"])
            self.assertEqual(dry["catalog_hash"], config["expected_catalog_hash"])
            self.assertEqual(dry["expected_catalog_hash"], config["expected_catalog_hash"])
            self.assertFalse((tmp / "registry.json").exists())
            # The old two-card selection exceeded 64 KiB; the raised host default (128 KiB)
            # now admits it, while an explicit --limit 65536 still reproduces the old refusal.
            two_refs = ["--skill", "pwn-exploit", "--refs", "references/kernel.md,references/kernel-bypass.md", "--json"]
            two = subprocess.run(
                [sys.executable, str(ROOT / "scripts/cdistill.py"), "bundle", "--config", str(cfg_path), *two_refs],
                capture_output=True, text=True,
            )
            self.assertEqual(two.returncode, 0, two.stderr + two.stdout)
            two_data = json.loads(two.stdout)
            self.assertTrue(two_data["ok"])
            self.assertEqual(two_data["host_limit_bytes"], 131072)
            self.assertLess(two_data["estimated_bytes"], 131072)
            self.assertIn("references/core-preconditions.md", two_data["required_references"])
            old_cap = subprocess.run(
                [sys.executable, str(ROOT / "scripts/cdistill.py"), "bundle", "--config", str(cfg_path), "--limit", "65536", *two_refs],
                capture_output=True, text=True,
            )
            self.assertEqual(old_cap.returncode, 1)
            old_data = json.loads(old_cap.stdout)
            self.assertFalse(old_data["ok"])
            self.assertEqual(old_data["host_limit_bytes"], 65536)
            good = subprocess.run(
                [sys.executable, str(ROOT / "scripts/cdistill.py"), "bundle", "--config", str(cfg_path),
                 "--skill", "pwn-exploit", "--refs", "references/kernel-bypass.md", "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(good.returncode, 0, good.stderr)
            good_data = json.loads(good.stdout)
            self.assertTrue(good_data["ok"])
            self.assertGreater(good_data["headroom_estimate"], 0)


if __name__ == "__main__":
    unittest.main()
