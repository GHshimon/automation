"""ポートフォリオ用の型（render のレイアウト・リールのグリッド検査・プロフィール検査）の単体テスト。
python3 -m unittest test_portfolio（scripts/sns_post で実行。Chrome 不要）"""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import qa
import render
import validate

ROOT = Path(__file__).resolve().parent
BRAND = json.loads((ROOT / "brands" / "craft.tech365" / "brand.json").read_text(encoding="utf-8"))
REEL = {"ratio": "9:16", "size": [1080, 1920], "safe_top_px": 220, "safe_bottom_px": 420}


def item(**kw):
    base = {"text": "見出し", "x": 100, "y": 900, "w": 800, "h": 100, "color": "rgb(17, 17, 17)",
            "bg": "rgb(255, 255, 255)", "font_px": 60, "weight": 700, "overflow": False}
    base.update(kw)
    return base


class Layouts(unittest.TestCase):
    def html(self, layout, **kw):
        spec = json.loads((ROOT / "examples" / "20261218-case-study.json").read_text(encoding="utf-8"))
        world = render.resolve_world(spec)
        slide = {"n": 2, "layout": layout, "title": "題名", "body": "本文", "label": "課題", **kw}
        return render.slide_html(spec, world, slide, 7, BRAND, ROOT / "fonts")

    def test_all_new_layouts_registered(self):
        for name in ("work_single", "case_cover", "case_point", "tag_list", "stat_result", "cta_contact", "reel_cover"):
            self.assertIn(name, render.LAYOUTS)

    def test_tags_and_stat_rendered(self):
        self.assertEqual(self.html("tag_list", items=["Python", "TouchDesigner"]).count("<li"), 2)
        self.assertIn('class="stat"', self.html("stat_result", stat="3週間"))

    def test_missing_asset_shows_placeholder(self):
        self.assertIn("placeholder", self.html("work_single", asset="assets/none.png"))

    def test_reel_cover_has_no_footer(self):
        self.assertNotIn('class="meta"', self.html("reel_cover"))

    def test_single_post_hides_count(self):
        spec = json.loads((ROOT / "examples" / "20261216-work-single.json").read_text(encoding="utf-8"))
        html = render.slide_html(spec, render.resolve_world(spec), spec["copy"]["slides"][0], 1, BRAND, ROOT / "fonts")
        self.assertNotIn("1/1", html)


class ReelGridCrop(unittest.TestCase):
    def test_center_is_ok(self):
        self.assertFalse(qa.check_text_boxes({"items": [item()]}, REEL, 1)["grid_crop"])

    def test_top_band_is_cut(self):
        # 3:4 表示では上下 240px ずつ切れる
        self.assertTrue(qa.check_text_boxes({"items": [item(y=230)]}, REEL, 1)["grid_crop"])


class Profile(unittest.TestCase):
    def test_brand_profile_ok(self):
        self.assertEqual(validate.check_profile(BRAND), [])

    def test_bio_too_long(self):
        b = copy.deepcopy(BRAND)
        b["profile"]["bio"] = ["あ" * 151]
        self.assertTrue(validate.check_profile(b))

    def test_ng_word_in_profile(self):
        b = copy.deepcopy(BRAND)
        b["profile"]["bio"] = ["絶対に満足"]
        self.assertTrue(any("ng_words" in e for e in validate.check_profile(b)))


if __name__ == "__main__":
    unittest.main()
