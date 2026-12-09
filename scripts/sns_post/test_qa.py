"""qa.py の単体テスト。python3 -m unittest test_qa（scripts/sns_post で実行。Chrome 不要）"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

import qa

FMT = {"ratio": "4:5", "size": [1080, 1350], "safe_top_px": 120, "safe_bottom_px": 120}
WORLD = {"palette": {"base": "#ffffff", "ink": "#111111", "accent": "#e4002b", "tolerance_delta_e": 10}}


def item(**kw):
    base = {"text": "見出し", "x": 72, "y": 400, "w": 900, "h": 100, "color": "rgb(17, 17, 17)",
            "bg": "rgb(255, 255, 255)", "font_px": 40, "weight": 700, "overflow": False}
    base.update(kw)
    return base


class Contrast(unittest.TestCase):
    def test_black_on_white(self):
        self.assertAlmostEqual(qa.contrast_ratio((0, 0, 0), (255, 255, 255)), 21, places=1)

    def test_parse_rgba(self):
        self.assertEqual(qa.parse_rgb("rgba(1, 2, 3, 0.5)"), (1, 2, 3, 0.5))


class TextBoxes(unittest.TestCase):
    def check(self, slide_n=2, **kw):
        return qa.check_text_boxes({"items": [item(**kw)]}, FMT, slide_n)

    def test_ok(self):
        self.assertFalse(any(self.check().values()))

    def test_outside_safe_zone(self):
        self.assertTrue(self.check(y=60)["safe_zone"])
        self.assertTrue(self.check(y=1200, h=100)["safe_zone"])

    def test_grid_crop_only_on_cover(self):
        self.assertTrue(self.check(slide_n=1, x=20)["grid_crop"])
        self.assertFalse(self.check(slide_n=2, x=20)["grid_crop"])

    def test_low_contrast_small_text(self):
        self.assertTrue(self.check(color="rgb(170, 170, 170)")["contrast"])

    def test_large_text_uses_3_0(self):
        # #949494 on white ≈ 3.0: 大きい文字は合格、小さい文字は不合格
        self.assertFalse(self.check(color="rgb(148, 148, 148)", font_px=80)["contrast"])
        self.assertTrue(self.check(color="rgb(148, 148, 148)", font_px=40)["contrast"])

    def test_min_font_and_overflow(self):
        r = self.check(font_px=18, overflow=True)
        self.assertTrue(r["min_font"] and r["overflow"])


class Palette(unittest.TestCase):
    def png(self, fill, patch=None):
        im = Image.new("RGB", (400, 500), fill)
        if patch:
            im.paste(patch, (0, 0, 200, 250))
        p = Path(tempfile.mkdtemp()) / "s.png"
        im.save(p)
        return p

    def test_in_palette_and_blends(self):
        mid = (136, 136, 136)  # base と ink の中間（文字のふち・グラデ）は許容
        ratio, msgs = qa.check_palette(self.png("#ffffff", mid), WORLD)
        self.assertEqual(msgs, [])
        self.assertLess(ratio, 0.01)

    def test_off_palette(self):
        ratio, msgs = qa.check_palette(self.png("#ffffff", "#00aa00"), WORLD)
        self.assertGreater(ratio, 0.2)
        self.assertTrue(msgs)


if __name__ == "__main__":
    unittest.main()
