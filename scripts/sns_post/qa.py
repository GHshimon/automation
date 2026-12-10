"""描画した投稿を検査する。qa_check 工程（描画後の検査）。

使い方（scripts/sns_post で実行。先に render.py で描画しておく）:
    python3 qa.py out/20261214-first-howto
    python3 qa.py out/20261214-first-howto --write-spec examples/20261214-first-howto.json  # 結果を spec の qa に書き戻す

検査項目（brand.qa_checks に入っているものだけ実行）:
  safe_zone       文字が上下の安全領域と左右の余白の内側にある
  grid_crop       1枚目の文字がプロフィールグリッド（3:4 表示）で切れない（4:5 は左右、9:16 は上下）
  overflow        文字が箱から横にはみ出していない
  min_font        文字が 24px 以上（スマホで読める大きさ）
  contrast>=4.5   文字と背景のコントラスト比（大きい文字は 3.0 以上）
  palette_in_world 画像の色が世界観のパレット（とその混色）から外れていない
  asset_missing   画像の依頼（asset_brief）がある枠に素材が入っている（常に実行）
結果は out/<id>/qa_report.json に保存。終了コード: 0=合格、1=不合格。
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIDE_PX = 72
LARGE_TEXT_PX = 48  # これ以上の文字はコントラスト 3.0 で可（WCAG の大きい文字に準じる）


# ---- 色の計算 ----

def parse_rgb(css: str) -> tuple[float, float, float, float]:
    nums = [float(x) for x in re.findall(r"[\d.]+", css)]
    r, g, b = nums[:3]
    a = nums[3] if len(nums) > 3 else 1.0
    return r, g, b, a


def hex_rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def rel_luminance(rgb) -> float:
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast_ratio(fg, bg) -> float:
    l1, l2 = sorted([rel_luminance(fg), rel_luminance(bg)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def rgb_to_lab(rgb) -> tuple[float, float, float]:
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb[:3])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def dist_to_segment(p, a, b) -> float:
    ab = [b[i] - a[i] for i in range(3)]
    ap = [p[i] - a[i] for i in range(3)]
    denom = sum(c * c for c in ab)
    t = 0.0 if denom == 0 else max(0.0, min(1.0, sum(ap[i] * ab[i] for i in range(3)) / denom))
    q = [a[i] + t * ab[i] for i in range(3)]
    return math.dist(p, q)


# ---- 検査 ----

def check_text_boxes(qa: dict, fmt: dict, slide_n: int) -> dict[str, list[str]]:
    w, h = fmt["size"]
    top, bottom = fmt.get("safe_top_px", 120), fmt.get("safe_bottom_px", 120)
    # プロフィールグリッドは 3:4 で表示される。4:5 は左右、9:16（リール）は上下が切れる
    crop = (w - h * 3 / 4) / 2 if fmt.get("ratio") == "4:5" else 0
    crop_v = (h - w * 4 / 3) / 2 if fmt.get("ratio") == "9:16" else 0
    res: dict[str, list[str]] = {"safe_zone": [], "grid_crop": [], "overflow": [], "min_font": [], "contrast": []}
    for it in qa["items"]:
        label = f"{slide_n}枚目「{it['text'][:12]}」"
        if it["y"] < top - 1 or it["y"] + it["h"] > h - bottom + 1 or it["x"] < SIDE_PX - 1 or it["x"] + it["w"] > w - SIDE_PX + 1:
            res["safe_zone"].append(f"{label} が安全領域の外（x={it['x']:.0f}, y={it['y']:.0f}, h={it['h']:.0f}）")
        if slide_n == 1 and crop and (it["x"] < crop or it["x"] + it["w"] > w - crop):
            res["grid_crop"].append(f"{label} がグリッド表示で切れる")
        if slide_n == 1 and crop_v and (it["y"] < crop_v or it["y"] + it["h"] > h - crop_v):
            res["grid_crop"].append(f"{label} がグリッド表示（3:4）で上下が切れる")
        if it.get("overflow"):
            res["overflow"].append(f"{label} が箱から横にはみ出している")
        if it["font_px"] < 24:
            res["min_font"].append(f"{label} の文字が {it['font_px']:.0f}px（24px 未満）")
        fg, bg = parse_rgb(it["color"]), parse_rgb(it["bg"])
        ratio = contrast_ratio(fg, bg)
        need = 3.0 if it["font_px"] >= LARGE_TEXT_PX else 4.5
        if ratio < need:
            res["contrast"].append(f"{label} のコントラスト {ratio:.2f}（{need} 以上が必要）")
    return res


def check_palette(png: Path, world: dict, max_off_ratio: float = 0.03) -> tuple[float, list[str]]:
    """パレット色どうしを結ぶ線分（グラデーション・文字のふち）から遠い色の面積比を返す"""
    from PIL import Image

    pal = world["palette"]
    colors = [pal[k] for k in ("base", "ink", "accent", "sub") if k in pal]
    rgbs = [hex_rgb(c) for c in colors]
    # 色どうしの混色（グラデーション・文字のふち・2色化した写真）は RGB で混ざるので、RGB 上で補間した点を Lab に直して線分でつなぐ
    pts = []
    for i in range(len(rgbs)):
        for j in range(i, len(rgbs)):
            line = [rgb_to_lab(tuple(rgbs[i][k] + (rgbs[j][k] - rgbs[i][k]) * t / 10 for k in range(3))) for t in range(11)]
            pts.append(line)
    segs = [(line[t], line[t + 1]) for line in pts for t in range(10)]
    tol = pal.get("tolerance_delta_e", 12)
    im = Image.open(png).convert("RGB")
    im = im.resize((im.width // 4, im.height // 4))
    counts = im.getcolors(maxcolors=im.width * im.height)
    total = sum(c for c, _ in counts)
    off = 0
    off_samples: dict[tuple, int] = {}
    cache: dict[tuple, bool] = {}
    for n, rgb in counts:
        q = tuple(v // 4 * 4 for v in rgb)
        if q not in cache:
            p = rgb_to_lab(q)
            cache[q] = min(dist_to_segment(p, a, b) for a, b in segs) > tol
        if cache[q]:
            off += n
            off_samples[q] = off_samples.get(q, 0) + n
    ratio = off / total
    msgs = []
    if ratio > max_off_ratio:
        top = sorted(off_samples.items(), key=lambda kv: -kv[1])[:3]
        hexes = ", ".join("#%02x%02x%02x" % c for c, _ in top)
        msgs.append(f"パレット外の色が {ratio:.1%}（上限 {max_off_ratio:.0%}）。多い色: {hexes}")
    return ratio, msgs


def run(out_dir: Path) -> dict:
    spec = json.loads((out_dir / "spec.json").read_text(encoding="utf-8"))
    brand = json.loads((ROOT / "brands" / spec["brand"] / "brand.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT))
    from render import resolve_world

    world = resolve_world(spec)
    enabled = set(brand["qa_checks"])
    report = {"id": spec["id"], "world": world["id"], "slides": [], "errors": [], "warnings": []}
    for qa_file in sorted(out_dir.glob("slide-*.qa.json")):
        qa = json.loads(qa_file.read_text(encoding="utf-8"))
        n = qa["slide"]
        if qa.get("error"):
            report["errors"].append(f"{n}枚目: {qa['error']}")
            continue
        if not qa.get("fonts_loaded", True):
            report["warnings"].append(f"{n}枚目: 見出し書体 {qa.get('display_font')} が fonts/ に無く、OSの代替フォントで描画")
        boxes = check_text_boxes(qa, spec["format"], n)
        for key, msgs in boxes.items():
            name = "contrast>=4.5" if key == "contrast" else key
            if name in enabled or key in ("overflow", "min_font", "grid_crop"):
                report["errors"] += msgs
        slide = {"n": n, "layout": qa["layout"]}
        if "palette_in_world" in enabled:
            ratio, msgs = check_palette(out_dir / qa_file.name.replace(".qa.json", ".png"), world)
            slide["off_palette"] = round(ratio, 4)
            if qa.get("has_photo") or qa["layout"] == "photo_band":
                report["warnings"] += [f"{n}枚目（写真・作品）: {m}" for m in msgs]  # 作品・写真の色は変えないので警告にとどめる
            else:
                report["errors"] += [f"{n}枚目: {m}" for m in msgs]
        report["slides"].append(slide)
    # 画像の依頼があるのに素材が無い枠（仮の IMAGE 枠のまま）は不合格
    for sl in spec["copy"].get("slides", []):
        if sl.get("asset_brief") and not (sl.get("asset") and (ROOT / sl["asset"]).exists()):
            report["errors"].append(f"asset_missing: {sl['n']}枚目の画像がまだ無い（asset_gen.py で用意する）")
    report["result"] = "pass" if not report["errors"] else "fail"
    (out_dir / "qa_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def write_back(spec_path: Path, report: dict) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["qa"] = {"checks": sorted({*json.loads((ROOT / "brands" / spec["brand"] / "brand.json").read_text(encoding="utf-8"))["qa_checks"]}),
                  "result": report["result"], "notes": report["errors"] + report["warnings"]}
    if report["result"] == "pass":
        spec["status"] = "qa_passed"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--write-spec", type=Path, help="結果を書き戻す post_spec のパス")
    a = ap.parse_args(argv)
    rep = run(a.out_dir)
    print(("合格" if rep["result"] == "pass" else "不合格") + f"  {rep['id']}（{len(rep['slides'])}枚）")
    for e in rep["errors"]:
        print(f"   ✗ {e}")
    for w in rep["warnings"]:
        print(f"   △ {w}")
    if a.write_spec:
        write_back(a.write_spec, rep)
    return 0 if rep["result"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
