"""asset_gen.py の単体テスト。python3 -m unittest test_asset_gen（scripts/sns_post で実行）"""

from __future__ import annotations

import json
import os
import stat
import tempfile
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


class CodexProvider(unittest.TestCase):
    """本物の codex の代わりに、generated_images へ画像を1枚置く偽コマンドで確かめる"""

    def test_picks_new_image(self):
        tmp = Path(tempfile.mkdtemp())
        home = tmp / "codex_home"
        (home / "generated_images" / "old").mkdir(parents=True)
        Image.new("RGB", (8, 8)).save(home / "generated_images" / "old" / "old.png")
        fake = tmp / "codex"
        fake.write_text(
            "#!/bin/sh\n"
            f"mkdir -p '{home}/generated_images/run'\n"
            f"python3 -c \"from PIL import Image; Image.new('RGB',(1536,1024),'white').save('{home}/generated_images/run/new.png')\"\n"
        )
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        env = {"CODEX_HOME": str(home), "CODEX_BIN": str(fake)}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            out = asset_gen.generate_codex("a desk", "3:2", tmp / "gen.png")
        finally:
            for k, v in old.items():
                os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        self.assertEqual(Image.open(out).size, (1536, 1024))


class AntigravityProvider(unittest.TestCase):
    """偽の agy が作業用フォルダの指定パスに画像を保存する場合"""

    def test_saves_into_workdir(self):
        tmp = Path(tempfile.mkdtemp())
        fake = tmp / "agy"
        fake.write_text(
            "#!/bin/sh\n"
            "python3 -c \"from PIL import Image; Image.new('RGB',(1536,1024),'white').save('image.png')\"\n"
            "echo '{\\\"status\\\":\\\"SUCCESS\\\"}'\n"
        )
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        old = os.environ.get("AGY_BIN")
        os.environ["AGY_BIN"] = str(fake)
        try:
            out = asset_gen.generate_antigravity("a desk", "3:2", tmp / "gen.png")
        finally:
            os.environ.pop("AGY_BIN") if old is None else os.environ.__setitem__("AGY_BIN", old)
        self.assertEqual(Image.open(out).size, (1536, 1024))
        self.assertTrue((tmp / "gen.agy" / "agy-output.json").exists())


if __name__ == "__main__":
    unittest.main()
