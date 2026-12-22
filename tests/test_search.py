import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from capdist import model, search  # noqa: E402


def card(cid, title, signals, aliases=None, anti=None):
    meta = {
        "schema": model.CARD_SCHEMA, "id": cid, "type": "reference", "title": title,
        "delivery": ["reference"], "signals": signals, "anti_signals": anti or [],
        "aliases": aliases or [], "failure_boundaries": ["limit"],
        "status": "active", "last_reviewed": "2026-12-22",
    }
    return model.Card(metadata=meta, body="", path=Path(f"/tmp/{cid}.md"), relpath=f"{cid}.md")


class SearchEvalTests(unittest.TestCase):
    def test_tokenize_multilingual(self):
        tokens = search.tokenize("固定数组越界 object-array writeup")
        self.assertIn("object", tokens)
        self.assertIn("object-array", tokens)
        self.assertIn("越界", tokens)
        self.assertIn("固定", tokens)

    def test_positive_ranking_and_negative_threshold(self):
        cards = [
            card("array-overflow", "固定数组越界", ["固定字段数组越界覆盖相邻计数", "负索引回调帧写"], ["object array overflow negative index"]),
            card("riscv-enclave", "RISC-V enclave OCALL", ["RISC-V enclave edgecall host runner"], ["riscv keystone"]),
        ]
        eval_data = {
            "schema": model.EVAL_SCHEMA, "top_k": 2, "min_score": 1.0,
            "thresholds": {"positive_hit_rate": 1.0, "max_negative_fp": 0},
            "queries": [
                {"id": "p", "kind": "positive", "query": "固定字段数组越界 负索引 回调帧", "expect": ["array-overflow"]},
                {"id": "n", "kind": "negative", "query": "RISC-V enclave edgecall OCALL", "forbid": ["array-overflow"]},
            ],
        }
        report = search.run_eval(cards, eval_data)
        self.assertTrue(report["summary"]["passed"])
        self.assertEqual(report["queries"][0]["rank"], 1)
        self.assertFalse(report["queries"][1]["false_positive"])

    def test_forbidden_hit_fails(self):
        cards = [card("a", "Alpha", ["same word"], ["same word"])]
        report = search.run_eval(cards, {
            "schema": model.EVAL_SCHEMA, "top_k": 1, "min_score": 0.0,
            "queries": [{"id": "n", "kind": "negative", "query": "same word", "forbid": ["a"]}],
        })
        self.assertFalse(report["summary"]["passed"])
        self.assertTrue(report["queries"][0]["false_positive"])

    def test_anti_signals_penalize_lookalike_queries(self):
        df_card = card(
            "df-pipe", "DF backward copy underflow",
            ["DF=1 backwards copy_from_user into adjacent pipe ring", "page cache write"],
            ["DF backwards copy_from_user"],
            anti=["ordinary pipe merge CVE-2022-0847 without DF or FMASK primitive"],
        )
        generic = card(
            "generic-pipe", "Ordinary pipe merge",
            ["pipe merge and page cache"], ["pipe merge CVE-2022-0847"],
        )
        hits = {hit.card.id: hit.score for hit in search.search([df_card, generic], "Dirty Pipe CVE-2022-0847 page cache merge", top_k=5, min_score=0.0)}
        self.assertIn("generic-pipe", hits)
        self.assertTrue("df-pipe" not in hits or hits["df-pipe"] < hits["generic-pipe"])
        # The DF-specific query still finds the DF card, and anti-signal text alone is not positive evidence.
        df_hits = search.search([df_card, generic], "DF backwards copy_from_user adjacent pipe ring", top_k=5, min_score=0.0)
        self.assertEqual(df_hits[0].card.id, "df-pipe")


if __name__ == "__main__":
    unittest.main()
