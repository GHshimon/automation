# sns_post — SNS投稿を工程ごとに作るためのスクリプト群

AI が道具として使える形で、SNS投稿を工程に分けて作る。各工程は `post_spec` の一部を埋め、検査で品質と再現性を確かめる。
最初の対象は個人 Instagram アカウント `craft.tech365`。

## 工程

```
brief_parse → purpose_select → copy_draft → layout_select → taste_apply → asset_gen → render → qa_check → (投稿) → metrics
   ロジカル（何を・誰に・どう並べるか）        センス（世界観の適用）        検査と計測
```

`post_spec.status` が今どの工程まで終わったかを示す（`brief` → `planned` → … → `qa_passed` → `posted` → `measured`）。

## ファイル

| パス | 中身 |
|---|---|
| `brands/<handle>/brand.json` | アカウント運用の設計図。目的・ターゲット・頻度・柱・使う世界観・NGルール。全投稿がこれに従う |
| `worlds/<id>.json` | 世界観（テイスト）1つ分。パレット・書体・構図・パラメータ・画像生成プロンプト |
| `examples/*.json` | `post_spec` の見本 |
| `schemas/*.schema.json` | 上の3種の JSON Schema |
| `validate.py` | スキーマ検査＋brand との突き合わせ（世界観・目的・枚数・文字数・ハッシュタグ・NGワード・AI表記） |

目的・型・世界観の id は「SNS投稿デザイン図鑑」に合わせている。世界観は図鑑の49種のうち、brand で使うものだけを `worlds/` に置く。

## 使い方

```sh
cd scripts/sns_post
python3 -m pip install -r requirements.txt
python3 validate.py --all                      # 全ファイルを検査
python3 validate.py examples/20261214-first-howto.json
python3 -m unittest test_validate              # テスト
```

`✗` はエラー（終了コード1）、`△` は警告。描画後の検査（安全領域・コントラスト・パレット内か）は render 工程を作るときに追加する。

## 次にやること

1. 最初の1本（`examples/20261214-first-howto.json`）を、文章 → 画像 → 描画 → 検査まで手作業もまじえて通す
2. うまくいった工程からスクリプト化する（taste_apply と render を最初の候補にする）
3. 投稿後の数値を `metrics` に取り込み、brand の KPI と比べる
