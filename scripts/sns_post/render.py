"""post_spec を世界観どおりの画像（1080×1350 など）に描画する。render 工程。

使い方（scripts/sns_post で実行）:
    python3 render.py examples/20261214-first-howto.json
    python3 render.py examples/20261214-first-howto.json --out out/ --chrome "/path/to/chrome"

出力: out/<spec id>/slide-01.png …、各枚の HTML、検査用の計測 slide-01.qa.json、一覧画像 contact.png
骨格（レイアウト）と見た目（世界観）を分けている。レイアウトは LAYOUTS、世界観ごとの飾りは DECOR に足す。
Chrome をヘッドレスで使う。見つからない時は --chrome か環境変数 CHROME で場所を渡す。
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIDE_PX = 72

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome",
    "chromium",
    "chromium-browser",
]


def find_chrome(explicit: str | None) -> str:
    for c in [explicit, os.environ.get("CHROME"), *CHROME_CANDIDATES]:
        if not c:
            continue
        if Path(c).exists():
            return c
        found = shutil.which(c)
        if found:
            return found
    sys.exit("Chrome が見つかりません。--chrome か環境変数 CHROME で場所を指定してください")


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def deep_merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def resolve_world(spec: dict, root: Path = ROOT) -> dict:
    world = load_json(root / "worlds" / f"{spec['world']['preset']}.json")
    return deep_merge(world, spec["world"].get("override", {}))


def font_stack(spec_font: str) -> tuple[str, int]:
    """'Noto Sans JP 900' → ('"Noto Sans JP", ...fallback', 900)"""
    m = re.match(r"^(.*?)\s+(\d{3})$", spec_font.strip())
    family, weight = (m.group(1), int(m.group(2))) if m else (spec_font, 400)
    fallback = '"Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic", "IPAGothic", sans-serif'
    return f'"{family}", {fallback}', weight


def font_faces(font_dir: Path) -> str:
    """fonts/ に Noto Sans JP の woff2 があれば読み込む（無ければ OS のフォントで描く）"""
    rules = []
    for f in sorted(font_dir.glob("noto-sans-jp-*-normal.woff2")):
        m = re.match(r"noto-sans-jp-(japanese|latin)-(\d{3})-normal", f.stem)
        if m:
            rules.append(
                f'@font-face{{font-family:"Noto Sans JP";font-weight:{m.group(2)};'
                f'src:url("{f.resolve().as_uri()}") format("woff2");}}'
            )
    return "\n".join(rules)


def esc(s: str) -> str:
    """HTML エスケープし、改行は <br> にする（見出しの改行位置を人が指定できる）"""
    return html.escape(s or "").replace("\n", "<br>")


def split_number(title: str) -> tuple[str, str]:
    """'1. 世界観を1つ決める' → ('1', '世界観を1つ決める')"""
    m = re.match(r"^\s*(\d+)[.．、)]\s*(.*)$", title or "")
    return (m.group(1), m.group(2)) if m else ("", title or "")


# ---- レイアウト（骨格）: 世界観に依存しない。色・書体は CSS 変数で受け取る ----

def l_typo_headline(s: dict, ctx: dict) -> str:
    digits = re.findall(r"\d+", s.get("title", ""))
    big = f'<div class="bignum" aria-hidden="true">{digits[0]}</div>' if digits and s["n"] == 1 else ""
    body = f'<p class="lead" data-qa="text">{esc(s.get("body"))}</p>' if s.get("body") else ""
    return f"""{big}<div class="stack bottom">
<div class="kicker" data-qa="text">{esc(ctx['kicker'])}</div>
<h1 class="h-xl" data-qa="text">{esc(s.get('title'))}</h1>{body}</div>"""


def img_tag(s: dict, cls: str = "photo") -> str:
    """素材があれば <img>、無ければ仮の IMAGE 枠（qa.py の asset_missing で不合格になる）"""
    asset = s.get("asset")
    if asset and (ROOT / asset).exists():
        return f'<img class="{cls}" src="{(ROOT / asset).resolve().as_uri()}" alt="">'
    return f'<div class="{cls} placeholder"><span>IMAGE</span></div>'


def l_photo_band(s: dict, ctx: dict) -> str:
    img = img_tag(s)
    return f"""<div class="band-photo">{img}</div>
<div class="band"><h2 class="h-l" data-qa="text">{esc(s.get('title'))}</h2>
<p class="body" data-qa="text">{esc(s.get('body'))}</p></div>"""


def l_numbered_list(s: dict, ctx: dict) -> str:
    num, title = split_number(s.get("title", ""))
    return f"""<div class="stack">
<div class="num" data-qa="text">{esc(num)}</div>
<div class="rule"></div>
<h2 class="h-l" data-qa="text">{esc(title)}</h2>
<p class="body" data-qa="text">{esc(s.get('body'))}</p></div>"""


def l_checklist(s: dict, ctx: dict) -> str:
    items = [i.strip() for i in re.split(r"→|\n|・", s.get("body", "")) if i.strip()]
    lis = "".join(f'<li data-qa="text"><i class="box"></i>{esc(i)}</li>' for i in items)
    return f"""<div class="stack">
<h2 class="h-l" data-qa="text">{esc(s.get('title'))}</h2><div class="rule"></div>
<ul class="checks">{lis}</ul></div>"""


# ---- 作品ポートフォリオ用（works 柱）: 作品画像は加工せず、枠と文字だけ世界観でそろえる ----

def l_work_single(s: dict, ctx: dict) -> str:
    """作品1枚見せ。作品は切り取らず枠に収める（object-fit: contain）"""
    meta = f'<p class="small" data-qa="text">{esc(s.get("meta"))}</p>' if s.get("meta") else ""
    return f"""<div class="work-frame">{img_tag(s, "work")}</div>
<div class="work-cap"><div class="kicker" data-qa="text">{esc(s.get('label') or ctx['kicker'])}</div>
<h2 class="h-m" data-qa="text">{esc(s.get('title'))}</h2>{meta}</div>"""


def l_case_cover(s: dict, ctx: dict) -> str:
    """制作事例の表紙。上に作品、下に事例番号と題名"""
    body = f'<p class="body-s" data-qa="text">{esc(s.get("body"))}</p>' if s.get("body") else ""
    return f"""<div class="band-photo tall">{img_tag(s)}</div>
<div class="band"><div class="kicker accent" data-qa="text">{esc(s.get('label') or 'Case')}</div>
<h1 class="h-l" data-qa="text">{esc(s.get('title'))}</h1>{body}</div>"""


def l_case_point(s: dict, ctx: dict) -> str:
    """事例の1項目（課題・作ったもの など）。画像があれば上に枠で置く"""
    pic = f'<div class="point-photo">{img_tag(s, "work")}</div>' if s.get("asset") or s.get("asset_brief") else ""
    return f"""{pic}<div class="stack{' tight' if pic else ''}">
<div class="label" data-qa="text">{esc(s.get('label'))}</div><div class="rule"></div>
<h2 class="h-l" data-qa="text">{esc(s.get('title'))}</h2>
<p class="body" data-qa="text">{esc(s.get('body'))}</p></div>"""


def l_tag_list(s: dict, ctx: dict) -> str:
    """使った技術・道具をタグで並べる"""
    tags = "".join(f'<li data-qa="text">{esc(t)}</li>' for t in s.get("items", []))
    body = f'<p class="body" data-qa="text">{esc(s.get("body"))}</p>' if s.get("body") else ""
    return f"""<div class="stack">
<div class="label" data-qa="text">{esc(s.get('label'))}</div><div class="rule"></div>
<h2 class="h-l" data-qa="text">{esc(s.get('title'))}</h2>
<ul class="tags">{tags}</ul>{body}</div>"""


def l_stat_result(s: dict, ctx: dict) -> str:
    """結果を大きな数字1つで見せる（検証済みの数字だけ）"""
    stat = f'<div class="stat" data-qa="text">{esc(s.get("stat"))}</div>' if s.get("stat") else ""
    return f"""<div class="stack">
<div class="label" data-qa="text">{esc(s.get('label'))}</div><div class="rule"></div>{stat}
<h2 class="h-l" data-qa="text">{esc(s.get('title'))}</h2>
<p class="body" data-qa="text">{esc(s.get('body'))}</p></div>"""


def l_cta_contact(s: dict, ctx: dict) -> str:
    """最後の1枚: 依頼の入口。できることを並べ、DM へ誘導"""
    lis = "".join(f'<li data-qa="text"><i class="box"></i>{esc(i)}</li>' for i in s.get("items", []))
    return f"""<div class="stack">
<h2 class="h-l" data-qa="text">{esc(s.get('title'))}</h2><div class="rule"></div>
<ul class="checks small">{lis}</ul>
<p class="lead strong" data-qa="text">{esc(s.get('body'))}</p></div>"""


def l_reel_cover(s: dict, ctx: dict) -> str:
    """リール表紙（9:16）。背景は動画の1コマをそのまま、文字は白い板に載せて中央 3:4 に収める"""
    meta = f'<p class="small" data-qa="text">{esc(s.get("meta"))}</p>' if s.get("meta") else ""
    return f"""<div class="reel-bg">{img_tag(s)}</div>
<div class="reel-panel"><div class="kicker accent" data-qa="text">{esc(s.get('label') or ctx['kicker'])}</div>
<h1 class="h-l" data-qa="text">{esc(s.get('title'))}</h1>{meta}</div>"""


LAYOUTS = {
    "typo_headline": l_typo_headline,
    "photo_band": l_photo_band,
    "numbered_list": l_numbered_list,
    "checklist": l_checklist,
    "work_single": l_work_single,
    "case_cover": l_case_cover,
    "case_point": l_case_point,
    "tag_list": l_tag_list,
    "stat_result": l_stat_result,
    "cta_contact": l_cta_contact,
    "reel_cover": l_reel_cover,
}
# 作品・写真が主役のレイアウト。qa.py はこれらのパレット外れを警告にとどめる（作品の色は変えない）
PHOTO_LAYOUTS = {"photo_band", "work_single", "case_cover", "reel_cover"}

BASE_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:var(--w);height:var(--h);overflow:hidden}
h1,h2,.lead,.body,.checks{word-break:auto-phrase;overflow-wrap:anywhere}
.page{position:relative;width:var(--w);height:var(--h);background:var(--base);color:var(--ink);
  font-family:var(--body-font);font-weight:var(--body-weight);overflow:hidden;line-break:strict}
.safe{position:absolute;left:var(--side);right:var(--side);top:var(--safe-top);bottom:var(--safe-bottom);
  display:flex;flex-direction:column;z-index:2}
.stack{display:flex;flex-direction:column;gap:36px;flex:1;justify-content:center}
.stack.bottom{justify-content:flex-end;padding-bottom:40px}
.kicker{font-family:var(--latin-font);font-weight:800;font-size:30px;letter-spacing:.12em;text-transform:uppercase}
.h-xl{font-family:var(--display-font);font-weight:var(--display-weight);font-size:118px;line-height:1.14;letter-spacing:-.01em}
.h-l{font-family:var(--display-font);font-weight:var(--display-weight);font-size:76px;line-height:1.22}
.lead{font-size:44px;line-height:1.6}
.body{font-size:42px;line-height:1.7}
.num{font-family:var(--latin-font);font-weight:900;font-size:300px;line-height:.82;color:var(--accent)}
.rule{height:6px;width:100%;background:var(--ink)}
.bignum{position:absolute;right:-40px;top:-20px;font-family:var(--latin-font);font-weight:900;font-size:820px;
  line-height:.8;color:var(--accent);z-index:-1}
.stack.bottom{position:relative;z-index:1}
.band-photo{position:absolute;left:calc(-1 * var(--side));right:calc(-1 * var(--side));top:calc(-1 * var(--safe-top));height:calc(var(--h) * .56);z-index:0}
.photo{width:100%;height:100%;object-fit:cover;display:block}
.placeholder{background:var(--sub);display:flex;align-items:center;justify-content:center}
.placeholder span{font-family:var(--latin-font);font-weight:900;font-size:64px;letter-spacing:.3em;color:var(--base)}
.band{margin-top:auto;display:flex;flex-direction:column;gap:28px;padding-bottom:20px;position:relative;z-index:1}
.band + .meta{margin-top:0}
.checks{list-style:none;display:flex;flex-direction:column;gap:34px;font-size:60px;font-weight:700}
.checks li{display:flex;align-items:center;gap:32px}
.box{width:64px;height:64px;border:8px solid var(--accent);flex:none}
.meta{display:flex;justify-content:space-between;align-items:flex-end;font-family:var(--latin-font);
  font-weight:700;font-size:26px;letter-spacing:.06em;margin-top:auto;padding-top:24px}
.h-m{font-family:var(--display-font);font-weight:var(--display-weight);font-size:60px;line-height:1.25}
.small{font-size:30px;line-height:1.5;font-weight:500}
.body-s{font-size:36px;line-height:1.6}
.kicker.accent,.label{color:var(--accent)}
.label{font-family:var(--display-font);font-weight:var(--display-weight);font-size:40px;letter-spacing:.08em}
.stack.tight{flex:none;gap:24px;padding-top:36px}
.work-frame{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:8px 0 32px}
.work{max-width:100%;max-height:100%;object-fit:contain;display:block}
.work.placeholder{width:100%;height:100%}
.work-cap{display:flex;flex-direction:column;gap:14px;padding-bottom:28px}
.band-photo.tall{height:calc(var(--h) * .6)}
.point-photo{height:440px;display:flex;align-items:center;justify-content:center;background:var(--sub)}
.point-photo .work{max-height:440px}
.tags{list-style:none;display:flex;flex-wrap:wrap;gap:20px}
.tags li{font-family:var(--latin-font);font-weight:700;font-size:38px;padding:14px 26px;border:4px solid var(--ink);line-height:1.1}
.stat{font-family:var(--latin-font);font-weight:900;font-size:220px;line-height:.9;color:var(--accent);letter-spacing:-.02em}
.checks.small{font-size:46px;gap:26px}
.checks.small .box{width:48px;height:48px;border-width:7px}
.lead.strong{font-weight:700}
.reel-bg{position:absolute;inset:calc(-1 * var(--safe-top)) calc(-1 * var(--side)) calc(-1 * var(--safe-bottom));z-index:0}
.reel-panel{position:relative;z-index:1;margin:auto 0;background:var(--base);padding:48px 52px;display:flex;flex-direction:column;gap:22px}
"""

# ---- 世界観ごとの飾り: 骨格の上に足すだけ。id が無い世界観は飾りなし ----
DECOR = {
    "swiss_grid": """
.page::before{content:"";position:absolute;left:var(--side);top:56px;width:180px;height:22px;background:var(--accent);z-index:3}
.meta{border-top:3px solid var(--ink)}
""",
    "risograph": """
.page{background-image:radial-gradient(color-mix(in srgb,var(--sub) 70%,transparent) 22%,transparent 24%);background-size:22px 22px}
.h-xl,.h-l,.num,.bignum{text-shadow:7px 5px 0 color-mix(in srgb,var(--accent) 85%,transparent)}
.num{color:var(--ink)}
.rule{background:var(--accent)}
""",
    "tech_gradient": """
.page{background:
  radial-gradient(circle at 100% 0%,color-mix(in srgb,var(--accent) 55%,transparent),transparent 45%),
  radial-gradient(circle at 0% 100%,color-mix(in srgb,var(--sub) 45%,transparent),transparent 40%),
  linear-gradient(color-mix(in srgb,var(--ink) 8%,transparent) 2px,transparent 2px) 0 0/90px 90px,
  linear-gradient(90deg,color-mix(in srgb,var(--ink) 8%,transparent) 2px,transparent 2px) 0 0/90px 90px,
  var(--base)}
.rule{background:linear-gradient(90deg,var(--accent),var(--sub))}
""",
}

# 描画後に DOM を測って <script id="qa-data"> に書き出す（--dump-dom で回収する）
MEASURE_JS = """
<script>
window.addEventListener('load', async () => {
  await document.fonts.ready;
  const bgOf = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const c = getComputedStyle(e).backgroundColor;
      if (c && !/rgba\\(.*,\\s*0\\)$/.test(c) && c !== 'transparent') return c;
    }
    return getComputedStyle(document.querySelector('.page')).backgroundColor;
  };
  const items = [...document.querySelectorAll('[data-qa="text"]')].filter(e => e.textContent.trim() && e.getClientRects().length).map(e => {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return {text: e.textContent.trim().slice(0, 40), x: r.left, y: r.top, w: r.width, h: r.height,
            color: cs.color, bg: bgOf(e), font_px: parseFloat(cs.fontSize), weight: +cs.fontWeight,
            overflow: e.scrollWidth > e.clientWidth + 2};
  });
  const s = document.createElement('script'); s.id = 'qa-data'; s.type = 'application/json';
  const fam = document.body.dataset.displayFont;
  const fonts_loaded = [...document.fonts].some(f => f.family.replace(/"/g, '') === fam && f.status === 'loaded');
  s.textContent = JSON.stringify({items, display_font: fam, fonts_loaded});
  document.body.appendChild(s);
});
</script>
"""


def slide_html(spec: dict, world: dict, slide: dict, total: int, brand: dict, font_dir: Path) -> str:
    w, h = spec["format"]["size"]
    pal = world["palette"]
    disp, disp_w = font_stack(world["typography"]["display"])
    disp_family = re.sub(r"\s+\d{3}$", "", world["typography"]["display"].strip())
    body, body_w = font_stack(world["typography"]["body"])
    latin, _ = font_stack(world["typography"].get("latin", world["typography"]["display"]))
    layout = LAYOUTS.get(slide["layout"], l_typo_headline)
    ctx = {"kicker": {"howto": "How to", "case_study": "Case", "behind_scenes": "Behind",
                      "roundup": "List", "data_trivia": "Data", "worldview": "Works"}.get(spec["purpose"], spec["purpose"])}
    handle = "@" + brand["account"]["handle"]
    # 下の帯（ハンドル名と枚数）。リール表紙は画面の操作ボタンと重なるので出さない
    count = f"{slide['n']}/{total}" if total > 1 else ""
    meta = "" if slide["layout"] == "reel_cover" else (
        f'<div class="meta" data-qa="text"><span>{esc(handle)}</span><span>{count}</span></div>')
    vars_css = (
        f":root{{--w:{w}px;--h:{h}px;--side:{SIDE_PX}px;"
        f"--safe-top:{spec['format'].get('safe_top_px', 120)}px;--safe-bottom:{spec['format'].get('safe_bottom_px', 120)}px;"
        f"--base:{pal['base']};--ink:{pal['ink']};--accent:{pal['accent']};--sub:{pal.get('sub', pal['ink'])};"
        f"--display-font:{disp};--display-weight:{disp_w};--body-font:{body};--body-weight:{body_w};--latin-font:{latin}}}"
    )
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<style>{font_faces(font_dir)}
{vars_css}{BASE_CSS}{DECOR.get(world['id'], '')}</style></head>
<body data-display-font="{esc(disp_family)}"><div class="page" data-layout="{esc(slide['layout'])}"><div class="safe">
{layout(slide, ctx)}
{meta}
</div></div>{MEASURE_JS}</body></html>"""


def chrome_run(chrome: str, args: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    base = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
            "--force-device-scale-factor=1", "--allow-file-access-from-files", "--virtual-time-budget=4000"]
    return subprocess.run(base + args, capture_output=True, text=True, timeout=timeout)


def render(spec_path: Path, out_root: Path, chrome: str, font_dir: Path = ROOT / "fonts") -> Path:
    spec = load_json(spec_path)
    brand = load_json(ROOT / "brands" / spec["brand"] / "brand.json")
    world = resolve_world(spec)
    slides = spec["copy"].get("slides") or [{"n": 1, "layout": "typo_headline", "title": spec["copy"]["headline"]}]
    w, h = spec["format"]["size"]
    out = out_root / spec["id"]
    out.mkdir(parents=True, exist_ok=True)
    unknown = sorted({s["layout"] for s in slides} - LAYOUTS.keys())
    if unknown:
        print(f"△ 未対応のレイアウト {unknown} は typo_headline で代用しました")
    with tempfile.TemporaryDirectory() as prof:
        for s in slides:
            stem = f"slide-{s['n']:02d}"
            page = out / f"{stem}.html"
            page.write_text(slide_html(spec, world, s, len(slides), brand, font_dir), encoding="utf-8")
            url = page.resolve().as_uri()
            common = [f"--user-data-dir={prof}", f"--window-size={w},{h}"]
            r = chrome_run(chrome, common + [f"--screenshot={(out / f'{stem}.png').resolve()}", url])
            if r.returncode != 0 or not (out / f"{stem}.png").exists():
                sys.exit(f"描画に失敗しました（{stem}）: {r.stderr[-500:]}")
            dom = chrome_run(chrome, common + ["--dump-dom", url]).stdout
            m = re.search(r'<script id="qa-data" type="application/json">(.*?)</script>', dom, re.S)
            qa = json.loads(html.unescape(m.group(1))) if m else {"items": [], "error": "計測できませんでした"}
            qa.update({"slide": s["n"], "layout": s["layout"], "size": [w, h],
                       "has_photo": s["layout"] in PHOTO_LAYOUTS or bool(s.get("asset"))})
            (out / f"{stem}.qa.json").write_text(json.dumps(qa, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"✓ {stem}.png")
    contact_sheet(out, len(slides), (w, h), cols=min(4, len(slides)))
    (out / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def contact_sheet(out: Path, n: int, size: tuple[int, int], cols: int = 4, thumb_w: int = 360) -> None:
    from PIL import Image

    tw, th = thumb_w, round(thumb_w * size[1] / size[0])
    rows = (n + cols - 1) // cols
    gap = 24
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * th + (rows + 1) * gap), "#e9e9e9")
    for i in range(n):
        im = Image.open(out / f"slide-{i + 1:02d}.png").convert("RGB").resize((tw, th), Image.LANCZOS)
        sheet.paste(im, (gap + (i % cols) * (tw + gap), gap + (i // cols) * (th + gap)))
    sheet.save(out / "contact.png")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "out")
    ap.add_argument("--chrome")
    a = ap.parse_args(argv)
    out = render(a.spec, a.out, find_chrome(a.chrome))
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
