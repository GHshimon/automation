"""validate.py の単体テスト。python3 -m unittest test_validate（scripts/sns_post で実行）"""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import validate

ROOT = Path(__file__).resolve().parent
EXAMPLE = json.loads((ROOT / "examples/20261214-first-howto.json").read_text(encoding="utf-8"))


def check(mutate):
    spec = copy.deepcopy(EXAMPLE)
    mutate(spec)
    return validate.check_post_spec(spec)


class RepoFiles(unittest.TestCase):
    def test_all_files_pass(self):
        self.assertEqual(validate.main(["--all"]), 0)


class PostSpecChecks(unittest.TestCase):
    def test_example_passes(self):
        errors, _ = check(lambda s: None)
        self.assertEqual(errors, [])

    def test_schema_error_stops_early(self):
        errors, _ = check(lambda s: s.pop("purpose"))
        self.assertTrue(errors and errors[0].startswith("schema:"))

    def test_world_not_in_brand(self):
        errors, _ = check(lambda s: s["world"].update(preset="glitch"))
        self.assertTrue(any(e.startswith("world_exists") for e in errors))
        self.assertTrue(any(e.startswith("world_allowed") for e in errors))

    def test_accent_world_warns(self):
        errors, warnings = check(lambda s: s["world"].update(preset="risograph"))
        self.assertEqual(errors, [])
        self.assertTrue(any("accent" in w for w in warnings))

    def test_purpose_not_allowed(self):
        errors, _ = check(lambda s: s.update(purpose="recruit"))
        self.assertTrue(any(e.startswith("purpose_allowed") for e in errors))

    def test_headline_too_long(self):
        errors, _ = check(lambda s: s["copy"].update(headline="あ" * 16))
        self.assertTrue(any(e.startswith("headline_budget") for e in errors))

    def test_too_many_hashtags(self):
        errors, _ = check(lambda s: s["caption"].update(hashtags=list("abcdef")))
        self.assertTrue(any(e.startswith("hashtags_max") for e in errors))

    def test_ng_word(self):
        errors, _ = check(lambda s: s["caption"].update(body="これは絶対うまくいく"))
        self.assertTrue(any("絶対" in e for e in errors))

    def test_slide_count_mismatch(self):
        errors, _ = check(lambda s: s["structure"].update(slides=8))
        self.assertTrue(any(e.startswith("slides_max") for e in errors))

    def test_twist_strength_over_limit(self):
        errors, _ = check(lambda s: s["world"].update(twist=[{"id": "glitch", "strength": 0.8}]))
        self.assertTrue(any(e.startswith("twist") for e in errors))

    def test_missing_ai_disclosure_warns(self):
        errors, warnings = check(lambda s: s["caption"].pop("ai_disclosure"))
        self.assertEqual(errors, [])
        self.assertTrue(any(w.startswith("ai_disclosure") for w in warnings))


if __name__ == "__main__":
    unittest.main()
