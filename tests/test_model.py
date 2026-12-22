import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from capdist import model, yaml_subset  # noqa: E402


class ModelTests(unittest.TestCase):
    def make(self, text, name="card.md"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return root, path

    def test_valid_method_card(self):
        body = "# Demo\n\n## When to use\n\nx\n\n## Procedure\n\n" + ("detail " * 40) + "\n"
        meta = {
            "schema": model.CARD_SCHEMA, "id": "demo-card", "type": "method", "title": "Demo",
            "delivery": ["injectable"], "maturity": "L3", "evidence_level": "E2", "scope": ["verified-local"],
            "signals": ["symptom"], "anti_signals": ["not this"], "aliases": ["demo alias"],
            "preconditions": ["pre"], "verification": ["verify"], "failure_boundaries": ["fails"],
            "counterexamples": ["other"], "source_refs": ["src-demo"], "status": "active", "last_reviewed": "2026-12-22",
        }
        root, path = self.make(model.render_card(meta, body))
        card = model.make_card(path, root)
        errors, warnings = model.validate_card(card, {})
        self.assertEqual(errors, [])
        self.assertFalse(card.legacy)

    def test_privacy_and_case(self):
        body = "# Demo\n\nflag{secret-value} session-12345678-1234-1234-1234-123456789abc\n"
        meta = {
            "schema": model.CARD_SCHEMA, "id": "bad-card", "type": "reference", "title": "Bad",
            "delivery": ["injectable"], "signals": ["s"], "failure_boundaries": ["f"],
            "status": "active", "last_reviewed": "2026-12-22",
        }
        root, path = self.make(model.render_card(meta, body), "bad.md")
        errors, _ = model.validate_card(model.make_card(path, root), {})
        self.assertTrue(any("privacy:flag_literal" in e for e in errors))
        self.assertTrue(any("privacy:session_id" in e for e in errors))
        # case cards may carry private details
        meta_case = {**meta, "id": "case-card", "type": "case", "delivery": ["reference"]}
        root2, path2 = self.make(model.render_card(meta_case, body), "case.md")
        errors2, _ = model.validate_card(model.make_card(path2, root2), {"allow_case_private": True})
        self.assertFalse(any("privacy" in e for e in errors2))

    def test_broken_link_detected(self):
        meta = {
            "schema": model.CARD_SCHEMA, "id": "link-card", "type": "reference", "title": "Link",
            "delivery": ["reference"], "signals": ["s"], "failure_boundaries": ["f"],
            "status": "active", "last_reviewed": "2026-12-22",
        }
        body = "# Link\n\nSee [missing](missing.md).\n"
        root, path = self.make(model.render_card(meta, body), "link.md")
        errors, _ = model.validate_card(model.make_card(path, root), {})
        self.assertTrue(any("broken link" in e for e in errors))

    def test_legacy_and_strict(self):
        root, path = self.make("# Legacy Card\n\nBody text.\n", "legacy.md")
        card = model.make_card(path, root)
        self.assertTrue(card.legacy)
        errors, warnings = model.validate_card(card, {}, strict=False)
        self.assertEqual(errors, [])
        self.assertTrue(warnings)
        errors_strict, _ = model.validate_card(card, {}, strict=True)
        self.assertTrue(errors_strict)

    def test_sidecar_metadata(self):
        body = "# Sidecar card\n\n## When to use\n\nx\n\n## Procedure\n\n" + ("body " * 50)
        root, path = self.make(body, "references/sidecar.md")
        sidecar = {
            "id": "sidecar-card", "type": "method", "title": "Sidecar", "delivery": ["injectable"],
            "signals": ["s"], "anti_signals": ["a"], "aliases": ["al"], "preconditions": ["p"],
            "verification": ["v"], "failure_boundaries": ["f"], "counterexamples": ["c"],
            "source_refs": ["src-x"], "status": "active", "last_reviewed": "2026-12-22",
            "schema": model.CARD_SCHEMA,
        }
        card = model.make_card(path, root, sidecar_meta=sidecar)
        self.assertFalse(card.legacy)
        errors, _ = model.validate_card(card, {})
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
