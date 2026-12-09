"""asset_gen.py の単体テスト。python3 -m unittest test_asset_gen（scripts/sns_post で実行）"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from PIL import Image

import asset_gen
import qa
from render import resolve_world

ROOT = Path(__file__).resolve().parent
SPEC = json.loads((ROOT / "examples/20261214-first-howto.json").read_text(encoding="utf-8"))
BRAND = json.loads((ROOT / "brands/craft.tech365/brand.json").read_text(encoding="utf-8"))


class Prompt(unittest.TestCase):
    def setUp(self):
        self.world = resolve_world(SPEC)
        self.slide = asset_gen.slides_with_brief(SPEC)[0]
        self.req = asset_gen.build_prompt(SPEC, self.slide, self.world, BRAND)

    def test_frame_and_aspect(self):
        self.assertEqual(self.req["frame_px"], [1080, 756])
        self.assertEqual(self.req["aspect"], "3:2")

    def test_brand_rules_in_prompt(self):
        self.assertIn("no human faces", self.req["prompt"])  # brand.identity.face = false
        self.assertIn("no text", self.req["prompt"])
        self.assertIn(self.world["image_prompt"], self.req["prompt"])

    def test_world_treatment_resolved(self):
        self.assertEqual(self.req["treatment"], self.world["image_treatment"])


class Treatment(unittest.TestCase):
    def test_duotone_stays_in_palette(self):
        world = resolve_world(SPEC)
        src = Image.radial_gradient("L").convert("RGB").resize((400, 300))
        src.paste((0, 160, 60), (0, 0, 200, 150))  # 緑の面があってもパレットに寄る
        out = asset_gen.apply_treatment(asset_gen.fit_frame(src, (300, 210)), "duotone", world["palette"])
        self.assertEqual(out.size, (300, 210))
        p = Path(self._testMethodName + ".png")
        try:
            out.save(p)
            ratio, msgs = qa.check_palette(p, world)
        finally:
            p.unlink(missing_ok=True)
        self.assertEqual(msgs, [])


if __name__ == "__main__":
    unittest.main()
