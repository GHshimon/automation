#!/bin/sh
# Noto Sans JP（SIL OFL）を fonts/ に取得する。無くても描画はできる（OS の代替フォントになる）
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
(cd "$tmp" && npm pack @fontsource/noto-sans-jp@5 --silent >/dev/null && tar xzf fontsource-noto-sans-jp-*.tgz)
mkdir -p fonts
for sub in japanese latin; do
  for w in 500 700 900; do
    cp "$tmp/package/files/noto-sans-jp-$sub-$w-normal.woff2" fonts/
  done
done
rm -rf "$tmp"
echo "fonts/ に Noto Sans JP を取得しました"
