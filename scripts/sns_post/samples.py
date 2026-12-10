"""作品の仮画像（サンプル）を作る。mon の実作品が届くまで、型の確認用に使う。

使い方（scripts/sns_post で実行）:
    python3 samples.py            # assets/samples/ に3枚書き出す

本番では使わない。実作品に差し替えるときは post_spec の asset を書き換える。
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "assets" / "samples"


def light_facade(w: int = 1600, h: int = 1200, seed: int = 3) -> Image.Image:
    """建物の壁に光の帯を投影したような絵（プロジェクションマッピングの見立て）"""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h), (8, 10, 22))
    d = ImageDraw.Draw(im)
    # 建物の壁と窓
    d.rectangle([w * .12, h * .18, w * .88, h * .95], fill=(24, 26, 40))
    for i in range(6):
        for j in range(4):
            x, y = w * (.18 + i * .12), h * (.28 + j * .16)
            d.rectangle([x, y, x + w * .06, y + h * .09], fill=(14, 15, 26))
    # 投影された光
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    for k in range(26):
        t = k / 25
        col = (int(40 + 215 * t), int(200 - 120 * t), int(255 - 60 * t))
        y0 = h * .18 + (h * .77) * t
        g.polygon([(w * .12, y0), (w * .88, y0 - h * .12 + rnd.random() * 40), (w * .88, y0 - h * .1), (w * .12, y0 + 16)], fill=col)
    glow = glow.filter(ImageFilter.GaussianBlur(6))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rectangle([w * .12, h * .18, w * .88, h * .95], fill=170)
    im.paste(glow, (0, 0), mask)
    return im.filter(ImageFilter.SMOOTH)


def particle_flow(w: int = 1200, h: int = 1500, seed: int = 7) -> Image.Image:
    """流れに沿って粒が動く軌跡（ジェネラティブ作品の見立て）"""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h), (245, 242, 236))
    d = ImageDraw.Draw(im)
    for _ in range(900):
        x, y = rnd.random() * w, rnd.random() * h
        col = rnd.choice([(20, 20, 20), (228, 0, 43), (60, 60, 60), (120, 120, 120)])
        pts = []
        for _ in range(40):
            a = math.sin(x * .004) * 2 + math.cos(y * .003) * 2
            x, y = x + math.cos(a) * 6, y + math.sin(a) * 6
            pts.append((x, y))
        d.line(pts, fill=col, width=2)
    return im


def installation_still(w: int = 1080, h: int = 1920, seed: int = 11) -> Image.Image:
    """暗い部屋で光の柱が並ぶ展示（リールの1コマの見立て）"""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h), (6, 6, 12))
    layer = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(9):
        x = w * (.08 + i * .105)
        col = (rnd.randint(60, 255), rnd.randint(40, 160), 255)
        d.rectangle([x, h * .15, x + 26, h * .85], fill=col)
    d.ellipse([w * .1, h * .8, w * .9, h * .95], fill=(40, 30, 90))
    layer = layer.filter(ImageFilter.GaussianBlur(14))
    return Image.blend(im, layer, .9)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, im in [("light-facade.png", light_facade()), ("particle-flow.png", particle_flow()),
                     ("installation-still.png", installation_still())]:
        im.save(OUT / name)
        print(f"✓ assets/samples/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
