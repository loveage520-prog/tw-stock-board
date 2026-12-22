#!/usr/bin/env bash
# 產生網站並發布到 gh-pages：每一步都有時間上限，失敗會重試一次並印出原因（以前失敗原因被丟掉，事後查不到）
set -uo pipefail
cd "$(dirname "$0")/.."
for i in 1 2; do
  if out=$(timeout 120 python cloud/build_site.py 2>&1) && out=$(timeout 120 bash cloud/git_push_dir.sh site gh-pages 2>&1); then
    echo "$(date '+%H:%M') 網頁已更新"; exit 0
  fi
  echo "$(date '+%H:%M') 網頁更新失敗（第 $i 次）：$(echo "$out" | tail -3)"
  sleep 10
done
exit 1
