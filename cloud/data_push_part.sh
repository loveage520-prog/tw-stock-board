#!/usr/bin/env bash
# 用法：data_push_part.sh "<pulse_data 底下的資料夾，空白分隔>" "<頁面檔，空白分隔>"
# 只更新 data 分支裡自己負責的部分：先取回雲端最新的 data 再覆蓋自己那幾個資料夾。
# 讀不到雲端就不推；推送當下雲端被別人更新了就重新合併再推（不會蓋掉別的工作的資料）
set -euo pipefail
cd "$(dirname "$0")/.."
dirs="$1"; pages="${2:-}"
for i in 1 2 3 4; do
  rm -rf .datapush && mkdir -p .datapush
  if ! { git fetch -q --depth 1 origin data 2>/dev/null && git archive FETCH_HEAD pulse_data | tar -x -C .datapush; }; then
    echo "讀不到雲端的 data 分支（第 $i 次）" >&2; sleep $((i * 10)); continue
  fi
  lease=$(git rev-parse FETCH_HEAD)
  mkdir -p .datapush/pulse_data/_pages
  for d in $dirs; do
    if [ -d "pulse_data/$d" ]; then rm -rf ".datapush/pulse_data/$d"; cp -a "pulse_data/$d" .datapush/pulse_data/; fi
  done
  for f in $pages; do [ -f "$f" ] && cp -f "$f" .datapush/pulse_data/_pages/; done
  if LEASE="$lease" bash cloud/git_push_dir.sh .datapush data; then rm -rf .datapush; exit 0; fi
  echo "雲端 data 剛被其他工作更新，重新合併（第 $i 次）" >&2
  sleep $((i * 5))
done
rm -rf .datapush
echo "⚠ 這次沒推送 $dirs，雲端保留原本的資料" >&2
exit 1
