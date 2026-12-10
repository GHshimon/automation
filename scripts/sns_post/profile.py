"""プロフィール欄（アイコン・名前・紹介文）とグリッドの見え方を確認する画像を作る。

使い方（scripts/sns_post で実行）:
    python3 profile.py craft.tech365                 # out/profile-craft.tech365/ に書き出す
    python3 profile.py craft.tech365 --grid out/20261216-work-single out/20261218-case-study ...

出力:
  icon-mark_red.png / icon-mark_white.png   アイコン候補（1080×1080。Instagram は丸く切り抜く）
  profile-preview.png                         スマホのプロフィール画面に近い見え方（アイコン・名前・紹介文・グリッド）
アイコン・名前・紹介文は brand.json の profile から取る。グリッドには各投稿の1枚目を 3:4 に切って並べる（新しい順に左上から）。
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import ROOT, chrome_run, esc, find_chrome, font_faces, load_json  # noqa: E402

ICON_PX = 1080


def icon_html(variant: str, mark: str, sub: str, pal: dict, font_dir: Path) -> str:
    bg, fg, bar = (pal["accent"], pal["base"], pal["base"]) if variant == "mark_red" else (pal["base"], pal["ink"], pal["accent"])
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{font_faces(font_dir)}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{ICON_PX}px;height:{ICON_PX}px;background:{bg};color:{fg};font-family:"Noto Sans JP",sans-serif;
  display:flex;align-items:center;justify-content:center;overflow:hidden}}
.box{{position:relative;display:flex;flex-direction:column;align-items:flex-start}}
.bar{{width:200px;height:34px;background:{bar};margin-bottom:26px}}
.mark{{font-weight:900;font-size:430px;line-height:.78;letter-spacing:-.04em}}
.sub{{font-weight:900;font-size:120px;line-height:1;align-self:flex-end;margin-top:20px;letter-spacing:.02em}}
</style></head><body><div class="box"><div class="bar"></div><div class="mark">{esc(mark)}</div><div class="sub">{esc(sub)}</div></div></body></html>"""


def shoot(chrome: str, html: str, out_png: Path, size: tuple[int, int]) -> None:
    with tempfile.TemporaryDirectory() as prof:
        page = out_png.with_suffix(".html")
        page.write_text(html, encoding="utf-8")
        r = chrome_run(chrome, [f"--user-data-dir={prof}", f"--window-size={size[0]},{size[1]}",
                                f"--screenshot={out_png.resolve()}", page.resolve().as_uri()])
        if r.returncode != 0 or not out_png.exists():
            sys.exit(f"描画に失敗しました（{out_png.name}）: {r.stderr[-400:]}")


def circle(im: Image.Image, d: int) -> Image.Image:
    im = im.convert("RGB").resize((d, d), Image.LANCZOS)
    mask = Image.new("L", (d * 4, d * 4), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, d * 4 - 1, d * 4 - 1], fill=255)
    out = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask.resize((d, d), Image.LANCZOS))
    return out


def grid_tile(png: Path, w: int) -> Image.Image:
    """1枚目をプロフィールグリッドと同じ 3:4 に中央で切る"""
    im = Image.open(png).convert("RGB")
    tw, th = (im.width, round(im.width * 4 / 3)) if im.width * 4 / 3 <= im.height else (round(im.height * 3 / 4), im.height)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    return im.crop((x, y, x + tw, y + th)).resize((w, round(w * 4 / 3)), Image.LANCZOS)


def preview_html(prof: dict, handle: str, icon_png: Path, pal: dict, font_dir: Path, width: int, height: int) -> str:
    bio = "".join(f"<div>{esc(line) or '&nbsp;'}</div>" for line in prof["bio"])
    link = f'<div class="link">{esc(prof["link"])}</div>' if prof.get("link") else '<div class="link muted">（リンク未設定）</div>'
    cat = f'<div class="cat">{esc(prof["category"])}</div>' if prof.get("category") else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{font_faces(font_dir)}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:{width}px;height:{height}px;background:#fff;color:#111;font-family:"Noto Sans JP",sans-serif;font-size:34px}}
.top{{display:flex;align-items:center;gap:56px;padding:56px 48px 28px}}
.top img{{width:230px;height:230px;border-radius:50%;border:2px solid #ddd}}
.handle{{font-weight:700;font-size:44px}}
.nums{{display:flex;gap:44px;margin-top:18px;font-size:30px}}
.nums b{{font-size:34px}}
.info{{padding:0 48px 30px;line-height:1.5}}
.name{{font-weight:700}}
.cat{{color:#777}}
.link{{color:#00376b;font-weight:600}}
.muted{{color:#999;font-weight:400}}
.btns{{display:flex;gap:16px;padding:0 48px 36px}}
.btns div{{flex:1;background:#efefef;border-radius:16px;text-align:center;padding:16px 0;font-weight:700;font-size:30px}}
</style></head><body>
<div class="top"><img src="{icon_png.resolve().as_uri()}"><div><div class="handle">{esc(handle)}</div>
<div class="nums"><span><b>0</b> 投稿</span><span><b>0</b> フォロワー</span><span><b>0</b> フォロー中</span></div></div></div>
<div class="info"><div class="name">{esc(prof["name"])}</div>{cat}{bio}{link}</div>
<div class="btns"><div>フォローする</div><div>メッセージ</div></div>
</body></html>"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("brand")
    ap.add_argument("--grid", nargs="*", type=Path, default=[], help="グリッドに並べる描画済みフォルダ（新しい順）")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--chrome")
    a = ap.parse_args(argv)

    brand = load_json(ROOT / "brands" / a.brand / "brand.json")
    prof = brand.get("profile")
    if not prof:
        sys.exit("brand.json に profile がありません")
    pal = load_json(ROOT / "worlds" / f"{brand['world']['primary']}.json")["palette"]
    font_dir = ROOT / "fonts"
    out = a.out or ROOT / "out" / f"profile-{a.brand}"
    out.mkdir(parents=True, exist_ok=True)
    chrome = find_chrome(a.chrome)
    icon = prof.get("icon", {})
    chosen = icon.get("variant", "mark_red")
    for v in ("mark_red", "mark_white"):
        shoot(chrome, icon_html(v, icon.get("mark", "ct"), icon.get("sub", ""), pal, font_dir), out / f"icon-{v}.png", (ICON_PX, ICON_PX))
        print(f"✓ icon-{v}.png")

    # 丸く切った見え方（大・小）を並べた比較画像
    cmp_im = Image.new("RGB", (1080, 560), "#ffffff")
    for i, v in enumerate(("mark_red", "mark_white")):
        src = Image.open(out / f"icon-{v}.png")
        for j, d in enumerate((360, 110)):
            c = circle(src, d)
            x = 60 + i * 520 + (0 if j == 0 else 390)
            y = 60 if j == 0 else 185
            cmp_im.paste(c, (x, y), c)
    for i, v in enumerate(("mark_red", "mark_white")):
        ImageDraw.Draw(cmp_im).text((60 + i * 520, 470), v + ("  (selected)" if v == chosen else ""), fill="#666")
    cmp_im.save(out / "icon-compare.png")
    print("✓ icon-compare.png")

    # プロフィール画面 + グリッド
    head_h = 760
    icon_png = ROOT / icon["file"] if chosen == "file" and icon.get("file") else out / f"icon-{chosen}.png"
    shoot(chrome, preview_html(prof, brand["account"]["handle"], icon_png, pal, font_dir, 1080, head_h),
          out / "profile-head.png", (1080, head_h))
    tile_w, gap = 358, 3
    tiles = [grid_tile(d / "slide-01.png", tile_w) for d in a.grid if (d / "slide-01.png").exists()]
    rows = max(1, (len(tiles) + 2) // 3)
    tile_h = round(tile_w * 4 / 3)
    sheet = Image.new("RGB", (1080, head_h + rows * (tile_h + gap)), "#ffffff")
    sheet.paste(Image.open(out / "profile-head.png").convert("RGB"), (0, 0))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % 3) * (tile_w + gap), head_h + (i // 3) * (tile_h + gap)))
    sheet.save(out / "profile-preview.png")
    print(f"✓ profile-preview.png（グリッド {len(tiles)}枚）")
    bio_len = len("\n".join(prof["bio"]))
    print(f"→ {out}  名前 {len(prof['name'])}/30字・紹介文 {bio_len}/150字")
    return 0


if __name__ == "__main__":
    sys.exit(main())
