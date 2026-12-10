"""post_spec / brand / world を検査する。

使い方（scripts/sns_post で実行）:
    python3 validate.py examples/20261214-first-howto.json
    python3 validate.py --all          # brands/ worlds/ examples/ をまとめて検査

終了コード: 0=合格、1=エラーあり。警告だけなら0。
描画後の検査（safe_zone・コントラスト・パレット）は render 工程ができてから追加する。
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
SCHEMAS = ROOT / "schemas"


@dataclass
class Report:
    path: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def schema_errors(obj, schema_name: str) -> list[str]:
    schema = load_json(SCHEMAS / schema_name)
    v = Draft202012Validator(schema)
    out = []
    for e in sorted(v.iter_errors(obj), key=lambda e: list(e.absolute_path)):
        loc = "/".join(str(p) for p in e.absolute_path) or "(root)"
        out.append(f"schema: {loc}: {e.message}")
    return out


def load_brand(handle: str, root: Path = ROOT):
    p = root / "brands" / handle / "brand.json"
    return load_json(p) if p.exists() else None


def world_ids(root: Path = ROOT) -> set[str]:
    return {p.stem for p in (root / "worlds").glob("*.json")}


def all_text(spec: dict) -> str:
    c = spec.get("copy", {})
    parts = [c.get("headline", ""), c.get("cta", {}).get("text", "")]
    for s in c.get("slides", []):
        parts += [s.get("title", ""), s.get("body", ""), s.get("label", ""), s.get("meta", ""), s.get("stat", ""), *s.get("items", [])]
    cap = spec.get("caption", {})
    parts += [cap.get("first_line", ""), cap.get("body", "")]
    return "\n".join(parts)


def check_post_spec(spec: dict, root: Path = ROOT) -> tuple[list[str], list[str]]:
    errors = schema_errors(spec, "post_spec.schema.json")
    warnings: list[str] = []
    if errors:
        return errors, warnings

    brand = load_brand(spec["brand"], root)
    if brand is None:
        return [f"brand: brands/{spec['brand']}/brand.json がない"], warnings

    preset = spec["world"]["preset"]
    if preset not in world_ids(root):
        errors.append(f"world_exists: worlds/{preset}.json がない")
    allowed_worlds = [brand["world"]["primary"], *brand["world"].get("accent", [])]
    if preset not in allowed_worlds:
        errors.append(f"world_allowed: {preset} は brand の世界観 {allowed_worlds} にない")
    elif preset != brand["world"]["primary"]:
        warnings.append(f"world_allowed: {preset} は accent（実験枠）。月1〜2本までにする")

    twist_rule = brand["world"].get("twist", {})
    for t in spec["world"].get("twist", []):
        if not twist_rule.get("allowed", False):
            errors.append("twist: brand で twist が許可されていない")
        elif t["strength"] > twist_rule.get("strength_max", 1):
            errors.append(f"twist: {t['id']} の strength {t['strength']} が上限 {twist_rule['strength_max']} を超える")

    if spec["purpose"] not in brand["catalog_refs"]["purposes"]:
        errors.append(f"purpose_allowed: {spec['purpose']} は brand で使う目的に入っていない")
    pattern = spec["structure"]["pattern"]
    if pattern != "single" and pattern not in brand["catalog_refs"]["carousel_types"]:
        errors.append(f"purpose_allowed: カルーセル型 {pattern} は brand で使う型に入っていない")

    pillars = {p["id"]: p for p in brand["content_pillars"]}
    if spec["pillar"] not in pillars:
        errors.append(f"pillar_exists: {spec['pillar']} は content_pillars にない")
    elif spec["purpose"] not in pillars[spec["pillar"]]["purposes"]:
        warnings.append(f"pillar_exists: 目的 {spec['purpose']} は柱 {spec['pillar']} の想定外")

    max_slides = brand.get("format", {}).get("carousel_max_slides")
    if max_slides and spec["structure"]["slides"] > max_slides:
        errors.append(f"slides_max: {spec['structure']['slides']}枚 > 上限{max_slides}枚")
    slides = spec["copy"].get("slides", [])
    if slides and len(slides) != spec["structure"]["slides"]:
        errors.append(f"slides_max: copy.slides が{len(slides)}枚、structure.slides は{spec['structure']['slides']}枚")

    budget = spec["copy"].get("text_budget", {})
    hl = spec["copy"]["headline"]
    if "headline" in budget and len(hl) > budget["headline"]:
        errors.append(f"headline_budget: 見出し{len(hl)}字 > {budget['headline']}字")
    if "body_per_slide" in budget:
        for s in slides:
            if len(s.get("body", "")) > budget["body_per_slide"]:
                errors.append(f"headline_budget: {s['n']}枚目の本文{len(s['body'])}字 > {budget['body_per_slide']}字")

    tags = spec.get("caption", {}).get("hashtags", [])
    if len(tags) > brand["voice"]["hashtags_max"]:
        errors.append(f"hashtags_max: {len(tags)}個 > {brand['voice']['hashtags_max']}個")

    text = all_text(spec)
    for w in brand["ng_rules"]["words"]:
        if w in text:
            errors.append(f"ng_words: 「{w}」が含まれている")

    if "ai_disclosure" in brand["qa_checks"] and brand["ng_rules"].get("ai_disclosure"):
        if not spec.get("caption", {}).get("ai_disclosure"):
            warnings.append("ai_disclosure: AI生成素材を使うなら caption.ai_disclosure を入れる")

    if spec["world"].get("mascot") and brand["identity"].get("mascot", {}).get("status") != "active":
        warnings.append("mascot: brand のマスコットがまだ確定していない")

    return errors, warnings


BIO_MAX = 150  # Instagram の紹介文の上限（改行も1字）


def check_profile(brand: dict) -> list[str]:
    prof = brand.get("profile")
    if not prof:
        return []
    errors = []
    bio = "\n".join(prof["bio"])
    if len(bio) > BIO_MAX:
        errors.append(f"profile: 紹介文が{len(bio)}字 > {BIO_MAX}字")
    text = prof["name"] + "\n" + bio
    for w in brand["ng_rules"]["words"]:
        if w in text:
            errors.append(f"ng_words: プロフィールに「{w}」が含まれている")
    return errors


def check_file(path: Path, root: Path = ROOT) -> Report:
    rep = Report(str(path))
    try:
        obj = load_json(path)
    except (OSError, json.JSONDecodeError) as e:
        rep.errors.append(f"read: {e}")
        return rep
    rel = path.resolve()
    if rel.name == "brand.json":
        rep.errors += schema_errors(obj, "brand.schema.json")
        if not rep.errors:
            ids = world_ids(root)
            for w in [obj["world"]["primary"], *obj["world"].get("accent", [])]:
                if w not in ids:
                    rep.errors.append(f"world_exists: worlds/{w}.json がない")
            share = sum(p["share"] for p in obj["content_pillars"])
            if abs(share - 1) > 0.01:
                rep.warnings.append(f"content_pillars: share の合計が {share:.2f}（1.0 が目安）")
            rep.errors += check_profile(obj)
    elif rel.parent.name == "worlds":
        rep.errors += schema_errors(obj, "world.schema.json")
        if not rep.errors and obj["id"] != path.stem:
            rep.errors.append(f"id: ファイル名 {path.stem} と id {obj['id']} が違う")
    else:
        rep.errors, rep.warnings = check_post_spec(obj, root)
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--all", action="store_true", help="brands/ worlds/ examples/ をすべて検査")
    a = ap.parse_args(argv)
    files = list(a.files)
    if a.all:
        files += sorted(ROOT.glob("brands/*/brand.json")) + sorted(ROOT.glob("worlds/*.json")) + sorted(ROOT.glob("examples/*.json"))
    if not files:
        ap.error("ファイルか --all を指定してください")
    failed = False
    for f in files:
        rep = check_file(f)
        mark = "OK " if rep.ok else "NG "
        print(f"{mark} {rep.path}")
        for e in rep.errors:
            print(f"   ✗ {e}")
        for w in rep.warnings:
            print(f"   △ {w}")
        failed |= not rep.ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
