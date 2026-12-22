import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from capdist import yaml_subset  # noqa: E402


class YamlSubsetTests(unittest.TestCase):
    def test_nested_mapping_and_lists(self):
        value = yaml_subset.loads(
            """
            schema: demo
            title: "hello: world"
            items:
              - one
              - two
            nested:
              enabled: true
              count: 3
              pattern: "^[a-z]+$"
            inline: [a, "b, c", 2]
            empty: []
            """
        )
        self.assertEqual(value["title"], "hello: world")
        self.assertEqual(value["items"], ["one", "two"])
        self.assertEqual(value["nested"], {"enabled": True, "count": 3, "pattern": "^[a-z]+$"})
        self.assertEqual(value["inline"], ["a", "b, c", 2])
        self.assertEqual(value["empty"], [])

    def test_sequence_of_mappings(self):
        value = yaml_subset.loads(
            """
            queries:
              - id: q1
                kind: positive
                query: "fresh symptom"
                expect: [alpha, beta]
              - id: q2
                kind: negative
                query: "other"
                forbid: [alpha]
            """
        )
        self.assertEqual(value["queries"][0]["expect"], ["alpha", "beta"])
        self.assertEqual(value["queries"][1]["forbid"], ["alpha"])

    def test_front_matter(self):
        meta, body = yaml_subset.load_frontmatter("---\nid: x\ntitle: Demo\n---\n\n# Heading\n\nBody\n")
        self.assertEqual(meta, {"id": "x", "title": "Demo"})
        self.assertEqual(body, "# Heading\n\nBody\n")
        self.assertEqual(yaml_subset.load_frontmatter("# no front matter\n"), (None, "# no front matter\n"))

    def test_dump_roundtrip(self):
        data = {
            "schema": "demo",
            "values": ["a", "b: c", "true", "line1\nline2", 2],
            "nested": {"x": None, "items": [{"id": "a", "n": 1}, {"id": "b", "n": 2}]},
        }
        text = yaml_subset.dumps(data)
        self.assertEqual(yaml_subset.loads(text), data)

    def test_rejects_unsupported(self):
        with self.assertRaises(yaml_subset.YamlError):
            yaml_subset.loads("value: |\n  block\n")
        with self.assertRaises(yaml_subset.YamlError):
            yaml_subset.loads("a: 1\n\tb: 2\n")


if __name__ == "__main__":
    unittest.main()
