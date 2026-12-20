#!/usr/bin/env bash
# 從 data 分支取回快取與上次產生的頁面，沒有的話就從空白開始
set -uo pipefail
cd "$(dirname "$0")/.."
ok=0
for i in 1 2 3; do  # 網路不穩時多試幾次
  if git fetch -q --depth 1 origin data 2>/dev/null; then ok=1; break; fi
  sleep $((i * 10))
done
if [ "$ok" = 1 ]; then
  git checkout -q FETCH_HEAD -- pulse_data 2>/dev/null && echo "已取回快取資料" || echo "data 分支是空的"
  git reset -q 2>/dev/null || true
else
  echo "還沒有 data 分支，從空白開始"
fi
mkdir -p pulse_data
[ -d pulse_data/_pages ] && cp -a pulse_data/_pages/. ./ || true
# 記下取回資料的時間：推送時只送出「這之後」本工作自己改過的檔案，其他工作同時更新的資料不會被舊檔蓋掉
sleep 1; touch .pull_stamp
