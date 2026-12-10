# sns_post — SNS投稿を工程ごとに作るためのスクリプト群

AI が道具として使える形で、SNS投稿を工程に分けて作る。各工程は `post_spec` の一部を埋め、検査で品質と再現性を確かめる。
最初の対象は個人 Instagram アカウント `craft.tech365`。

## 工程

```
brief_parse → purpose_select → copy_draft → layout_select → taste_apply → asset_gen → render → qa_check → (投稿) → metrics
   ロジカル（何を・誰に・どう並べるか）        センス（世界観の適用）        検査と計測
```

`post_spec.status` が今どの工程まで終わったかを示す（`brief` → `planned` → … → `qa_passed` → `posted` → `measured`）。

タスクと進捗は [TASKS.md](TASKS.md) にまとめています。

## ファイル

| パス | 中身 |
|---|---|
| `brands/<handle>/brand.json` | アカウント運用の設計図。目的・ターゲット・頻度・柱・使う世界観・NGルール。全投稿がこれに従う |
| `worlds/<id>.json` | 世界観（テイスト）1つ分。パレット・書体・構図・パラメータ・画像生成プロンプト |
| `examples/*.json` | `post_spec` の見本 |
| `schemas/*.schema.json` | 上の3種の JSON Schema |
| `validate.py` | 描画前の検査。スキーマ＋brand との突き合わせ（世界観・目的・枚数・文字数・ハッシュタグ・NGワード・AI表記） |
| `render.py` | render 工程。post_spec × 世界観 → 1枚ずつの PNG と一覧画像。骨格（`LAYOUTS`）と世界観の飾り（`DECOR`）を分けている。Chrome をヘッドレスで使う |
| `qa.py` | 描画後の検査。安全領域・グリッド表示での切れ・はみ出し・文字の大きさ・コントラスト・パレット外の色 |
| `asset_gen.py` | asset_gen 工程。`asset_brief` から世界観の `image_prompt` とブランドのNG（顔なし・文字なし等）を織り込んだ指示文を作り、生成画像を枠に切り抜いてパレットへ寄せる（duotone / tritone） |
| `profile.py` | プロフィール欄の確認画像。brand の `profile`（名前・紹介文・アイコン）からアイコン候補と、スマホのプロフィール画面＋3:4 グリッドに近い見え方を作る |
| `samples.py` | 作品の仮画像を `assets/samples/` に作る（実作品が届くまでの型の確認用） |
| `get_fonts.sh` | Noto Sans JP を `fonts/` に取得（任意。無ければ OS のフォントで描く） |

目的・型・世界観の id は「SNS投稿デザイン図鑑」に合わせている。世界観は図鑑の49種のうち、brand で使うものだけを `worlds/` に置く。

## 使い方

```sh
cd scripts/sns_post
python3 -m pip install -r requirements.txt
python3 validate.py --all                      # 全ファイルを検査
python3 validate.py examples/20261214-first-howto.json
./get_fonts.sh                                 # 任意
python3 asset_gen.py plan examples/20261214-first-howto.json      # 画像の指示文を作る
python3 asset_gen.py generate examples/20261214-first-howto.json --provider antigravity  # Mac の Antigravity CLI で生成
python3 asset_gen.py generate examples/20261214-first-howto.json --provider codex --model gpt-6-sol  # Mac の Codex で生成
python3 asset_gen.py import examples/20261214-first-howto.json --slide 2 --file 生成した画像.png  # 外で作った画像を取り込む
python3 render.py examples/20261214-first-howto.json   # → out/20261214-first-howto/
python3 qa.py out/20261214-first-howto
python3 -m unittest test_validate test_qa test_asset_gen test_portfolio   # テスト（Chrome 不要）
```

### 作品ポートフォリオ用の型

| 見本 | 型 | レイアウト |
|---|---|---|
| `examples/20261216-work-single.json` | 作品1枚見せ（4:5） | `work_single`：作品は切らずに枠へ収め、作品名・種類・年・道具を添える |
| `examples/20261218-case-study.json` | 制作事例カルーセル（7枚） | `case_cover` → `case_point`（課題・作ったもの・進め方）→ `tag_list`（技術）→ `stat_result`（結果）→ `cta_contact`（依頼の入口） |
| `examples/20261220-reel-cover.json` | リール表紙（9:16、1080×1920） | `reel_cover`：背景は動画の1コマ、文字は白い板に載せて中央の 3:4（グリッドで見える範囲）に収める。安全領域は上220・下420px |

作品・写真が主役のレイアウト（`PHOTO_LAYOUTS`）は、パレット外の色を警告にとどめる（作品の色は変えない）。
リールは qa.py がグリッド表示（3:4）で上下 240px が切れるのを検査する。

```sh
python3 samples.py                                   # 仮の作品画像
python3 render.py examples/20261218-case-study.json && python3 qa.py out/20261218-case-study
python3 profile.py craft.tech365 --grid out/20261220-reel-cover out/20261218-case-study out/20261216-work-single
```

`✗` はエラー（終了コード1）、`△` は警告。画像（`assets/`）と描画結果（`out/`）は git に入れない。`asset_gen.py` が指示文と元画像を `out/<id>/assets/` に残すので、同じ条件で作り直せる。
`qa.py --write-spec <spec>` で結果を post_spec の `qa` に書き戻し、合格なら status を `qa_passed` にする。
Chrome は Mac の標準の場所を自動で探す。別の場所なら `--chrome` か環境変数 `CHROME` で渡す。

### 世界観の差し替え

post_spec の `world.preset` を変えるだけで、同じ文章と骨格のまま見た目が変わる。新しい世界観は `worlds/<id>.json` を足し、必要なら `render.py` の `DECOR` に飾りの CSS を足す。
qa.py は世界観の定義そのものの不備も拾う（例: risograph の文字色 `#0078bf` は背景とのコントラストが 4.16 で基準未満だったため `#0062a8` に修正した）。

## 次にやること

1. 画像生成は `asset_gen.py generate --provider codex`（Mac の Codex CLI、ChatGPT の利用枠）を標準にする。`--provider openai` は OPENAI_API_KEY で動く。Canva などで作った画像は `import` で取り込む
2. copy_draft: brief から文章とスライド構成を作る工程をスクリプト化する
3. 投稿後の数値を `metrics` に取り込み、brand の KPI と比べる
