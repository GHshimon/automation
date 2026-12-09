"""画像素材を用意する。asset_gen 工程。

post_spec の copy.slides[].asset_brief から、世界観とブランドのNGルールを織り込んだ画像生成の指示文を組み立て、
生成した画像を枠の大きさに切り抜き、世界観のパレットへ寄せて assets/<spec id>/ に保存する。

使い方（scripts/sns_post で実行）:
    python3 asset_gen.py plan examples/20261214-first-howto.json
        → 指示文を out/<id>/assets/slide-02.prompt.json に書き出して表示（どの画像生成AIにも渡せる）
    python3 asset_gen.py import examples/20261214-first-howto.json --slide 2 --file ~/Downloads/gen.png
        → 外で生成した画像を取り込み、切り抜き・パレット処理して spec の asset の場所へ保存
    python3 asset_gen.py generate examples/20261214-first-howto.json --provider codex
        → Codex CLI の画像生成（$imagegen、ChatGPT の利用枠を使う。API キー不要）で生成してそのまま取り込む
    python3 asset_gen.py generate examples/20261214-first-howto.json --provider antigravity
        → Antigravity CLI（agy）のエージェントに画像生成を頼み、指定の場所に保存させて取り込む
    python3 asset_gen.py generate examples/20261214-first-howto.json --provider openai
        → OPENAI_API_KEY があれば API で生成してそのまま取り込む

取り込み時に元画像と処理前後を out/<id>/assets/ に残すので、同じ指示文・同じ処理で作り直せる。
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from render import resolve_world  # noqa: E402

# レイアウトごとの画像枠の大きさ（render.py の CSS と合わせる）
FRAME = {
    "photo_band": lambda w, h: (w, round(h * 0.56)),
}

KIND_WORDS = {
    "photo": "editorial photograph, natural light, sharp focus",
    "illustration": "flat illustration",
    "3d": "3D render, soft studio lighting",
    "diagram": "simple diagram, clean vector shapes",
}


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def aspect_label(w: int, h: int) -> str:
    """画像生成AIが受け付ける代表的な比率のうち近いもの"""
    options = {"1:1": 1, "4:3": 4 / 3, "3:2": 3 / 2, "16:9": 16 / 9, "3:4": 3 / 4, "4:5": 4 / 5, "9:16": 9 / 16}
    r = w / h
    return min(options, key=lambda k: abs(options[k] - r))


def build_prompt(spec: dict, slide: dict, world: dict, brand: dict) -> dict:
    brief = slide["asset_brief"]
    w, h = FRAME.get(slide["layout"], lambda w, h: (w, h))(*spec["format"]["size"])
    treatment = brief.get("treatment", "world")
    if treatment == "world":
        treatment = world.get("image_treatment", "none")
    rules = ["no text, no letters, no numbers, no logos, no watermarks",
             "not in the style of any specific living artist, studio or brand"]
    ident = brand.get("identity", {})
    if not ident.get("face", True):
        rules.append("no human faces; if a person appears show only hands or a figure from behind")
    if treatment in ("duotone", "tritone"):
        rules.append("strong tonal contrast and clear shapes so it reads well in two or three colors")
    parts = [brief["subject"], KIND_WORDS.get(brief.get("kind", "photo"), ""), world.get("image_prompt", world["prompt"]),
             f"composition leaves calm space, aspect ratio {aspect_label(w, h)}"]
    prompt = ". ".join(p for p in parts if p) + ". " + "; ".join(rules) + "."
    return {"spec": spec["id"], "slide": slide["n"], "world": world["id"], "prompt": prompt,
            "aspect": aspect_label(w, h), "frame_px": [w, h], "treatment": treatment,
            "target": slide.get("asset") or f"assets/{spec['id']}/slide-{slide['n']:02d}.png"}


def slides_with_brief(spec: dict) -> list[dict]:
    return [s for s in spec["copy"].get("slides", []) if s.get("asset_brief")]


# ---- パレットへ寄せる処理 ----

def hex_rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def apply_treatment(im: Image.Image, treatment: str, palette: dict) -> Image.Image:
    if treatment == "none":
        return im.convert("RGB")
    gray = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    ink, base, accent = hex_rgb(palette["ink"]), hex_rgb(palette["base"]), hex_rgb(palette["accent"])
    if treatment == "duotone":
        return ImageOps.colorize(gray, black=ink, white=base)
    if treatment == "tritone":
        return ImageOps.colorize(gray, black=ink, mid=accent, white=base, blackpoint=0, midpoint=110, whitepoint=230)
    raise ValueError(f"未対応の処理: {treatment}")


def fit_frame(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS, centering=(0.5, 0.5))


def import_image(spec_path: Path, slide_n: int, src: Path, out_root: Path = ROOT / "out") -> Path:
    spec = load_json(spec_path)
    brand = load_json(ROOT / "brands" / spec["brand"] / "brand.json")
    world = resolve_world(spec)
    slide = next((s for s in slides_with_brief(spec) if s["n"] == slide_n), None)
    if slide is None:
        sys.exit(f"{slide_n}枚目に asset_brief がありません")
    req = build_prompt(spec, slide, world, brand)
    work = out_root / spec["id"] / "assets"
    work.mkdir(parents=True, exist_ok=True)
    raw = Image.open(src)
    raw.convert("RGB").save(work / f"slide-{slide_n:02d}.source.png")
    fitted = fit_frame(raw, tuple(req["frame_px"]))
    final = apply_treatment(fitted, req["treatment"], world["palette"])
    target = ROOT / req["target"]
    target.parent.mkdir(parents=True, exist_ok=True)
    final.save(target, optimize=True)
    req["source"] = str(src)
    (work / f"slide-{slide_n:02d}.prompt.json").write_text(json.dumps(req, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


# ---- API で生成（キーがある時だけ） ----

def generate_openai(prompt: str, aspect: str, dest: Path) -> Path:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        sys.exit("OPENAI_API_KEY がありません。plan で指示文を出し、別の生成AIで作って import してください")
    size = GEN_SIZE.get(aspect, "1536x1024")
    body = json.dumps({"model": os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1"), "prompt": prompt, "size": size, "n": 1}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/images/generations", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.load(r)
    dest.write_bytes(base64.b64decode(data["data"][0]["b64_json"]))
    return dest


GEN_SIZE = {"1:1": "1024x1024", "3:4": "1024x1536", "4:5": "1024x1536", "9:16": "1024x1536"}


def codex_images_dir() -> Path:
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "generated_images"


def list_images(d: Path) -> set[Path]:
    return {p for p in d.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")} if d.exists() else set()


def generate_codex(prompt: str, aspect: str, dest: Path, timeout: int = 600, model: str | None = None) -> Path:
    """Codex CLI に $imagegen で生成させ、generated_images に増えた画像を dest にコピーする"""
    codex = os.environ.get("CODEX_BIN") or shutil.which("codex")
    if not codex:
        sys.exit("codex コマンドが見つかりません。Codex CLI を入れるか CODEX_BIN で場所を指定してください")
    out_dir = codex_images_dir()
    before = list_images(out_dir)
    started = time.time()
    size = GEN_SIZE.get(aspect, "1536x1024")
    instruction = (f"$imagegen Generate exactly one image, {size} pixels. Do not edit any files. "
                   f"Image description: {prompt}")
    model = model or os.environ.get("CODEX_MODEL")
    cmd = [codex, "exec", "--skip-git-repo-check", *(["-m", model] if model else []), instruction]
    r = subprocess.run(cmd,
                       capture_output=True, text=True, timeout=timeout)
    new = [p for p in list_images(out_dir) - before if p.stat().st_mtime >= started - 1]
    if not new:
        sys.exit(f"Codex が画像を作れませんでした（終了コード {r.returncode}）\n{(r.stdout + r.stderr)[-800:]}")
    newest = max(new, key=lambda p: p.stat().st_mtime)
    dest = dest.with_suffix(newest.suffix)
    shutil.copy2(newest, dest)
    return dest


def generate_antigravity(prompt: str, aspect: str, dest: Path, timeout: int = 900, model: str | None = None,
                         allow_all: bool = False) -> Path:
    """agy -p でエージェントに画像を1枚作らせ、作業用フォルダに保存させる。
    書き込みの許可が無いとヘッドレスでは黙って拒否されるので、~/.gemini/antigravity-cli/settings.json の
    permissions.allow で許すか、--allow-all（--dangerously-skip-permissions）を付ける。"""
    agy = os.environ.get("AGY_BIN") or shutil.which("agy")
    if not agy:
        sys.exit("agy コマンドが見つかりません。Antigravity CLI を入れるか AGY_BIN で場所を指定してください")
    work = dest.parent / f"{dest.stem}.agy"
    work.mkdir(parents=True, exist_ok=True)
    before = list_images(work)
    started = time.time()
    target = work / "image.png"
    instruction = (
        "Use your image generation tool to create exactly one image and save it as a PNG file at "
        f"{target}. Aspect ratio {aspect}, as large as the tool allows. Do not create or edit any other files. "
        f"When done, reply with only the saved file path.\n\nImage description: {prompt}")
    model = model or os.environ.get("AGY_MODEL")
    cmd = [agy, "-p", instruction, "--output-format", "json", "--print-timeout", f"{timeout // 60}m",
           *(["--model", model] if model else []), *(["--dangerously-skip-permissions"] if allow_all else [])]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 60, cwd=work)
    (work / "agy-output.json").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
    new = [p for p in list_images(work) - before if p.stat().st_mtime >= started - 1]
    if not new:
        sys.exit(f"Antigravity が画像を保存しませんでした（終了コード {r.returncode}）。ログ: {work / 'agy-output.json'}\n"
                 f"{(r.stdout + r.stderr)[-800:]}")
    newest = max(new, key=lambda p: p.stat().st_mtime)
    dest = dest.with_suffix(newest.suffix)
    shutil.copy2(newest, dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_plan = sub.add_parser("plan", help="指示文を作る")
    p_plan.add_argument("spec", type=Path)
    p_imp = sub.add_parser("import", help="生成済みの画像を取り込む")
    p_imp.add_argument("spec", type=Path)
    p_imp.add_argument("--slide", type=int, required=True)
    p_imp.add_argument("--file", type=Path, required=True)
    p_gen = sub.add_parser("generate", help="API で生成して取り込む")
    p_gen.add_argument("spec", type=Path)
    p_gen.add_argument("--provider", choices=["codex", "antigravity", "openai"], default="codex")
    p_gen.add_argument("--model", help="生成に使うモデル（codex は CODEX_MODEL、antigravity は AGY_MODEL でも指定可）")
    p_gen.add_argument("--allow-all", action="store_true", help="antigravity: 確認なしで書き込みを許す（--dangerously-skip-permissions）")
    a = ap.parse_args(argv)

    spec = load_json(a.spec)
    brand = load_json(ROOT / "brands" / spec["brand"] / "brand.json")
    world = resolve_world(spec)
    if a.cmd == "import":
        print(f"✓ {import_image(a.spec, a.slide, a.file).relative_to(ROOT)}")
        return 0
    work = ROOT / "out" / spec["id"] / "assets"
    work.mkdir(parents=True, exist_ok=True)
    for s in slides_with_brief(spec):
        req = build_prompt(spec, s, world, brand)
        (work / f"slide-{s['n']:02d}.prompt.json").write_text(json.dumps(req, ensure_ascii=False, indent=2), encoding="utf-8")
        if a.cmd == "plan":
            print(f"■ {s['n']}枚目（{req['aspect']}、処理: {req['treatment']}）\n{req['prompt']}\n")
        else:
            dest = work / f"slide-{s['n']:02d}.generated.png"
            if a.provider == "codex":
                raw = generate_codex(req["prompt"], req["aspect"], dest, model=a.model)
            elif a.provider == "antigravity":
                raw = generate_antigravity(req["prompt"], req["aspect"], dest, model=a.model, allow_all=a.allow_all)
            else:
                raw = generate_openai(req["prompt"], req["aspect"], dest)
            print(f"✓ {import_image(a.spec, s['n'], raw).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
