#!/usr/bin/env bash
# 盤中／盤後工作把 pulse_data 和產生好的頁面推回 data 分支
# 做法：每次都從雲端「最新」的 data 開始，只蓋上本工作自己改過的檔案，再推送；
# 推送時若雲端剛好被別的工作更新（美股、本益比、走勢線…），就重新合併再推，不會把別人的資料蓋掉。
set -euo pipefail
cd "$(dirname "$0")/.."
python cloud/prune.py
mkdir -p pulse_data/_pages
for f in sector_flow.html dashboard.html market_board_fragment.html post_board_fragment.html extra_board_fragment.html etf_board_fragment.html us_live_fragment.html us_flow_fragment.html morning_fragment.html markets_data.js; do
  [ -f "$f" ] || continue
  # 取回之後沒重新產生的頁面（例如盤中工作手上的美股頁）是舊的，不送，免得蓋掉別的工作剛更新的版本
  if [ ! -f .pull_stamp ] || [ "$f" -nt .pull_stamp ]; then cp -p "$f" pulse_data/_pages/; fi
done
for i in 1 2 3 4; do
  rm -rf .datapush && mkdir -p .datapush
  if ! { git fetch -q --depth 1 origin data 2>/dev/null && git archive FETCH_HEAD pulse_data | tar -x -C .datapush; }; then
    echo "讀不到雲端的 data 分支（第 $i 次）" >&2; sleep $((i * 10)); continue
  fi
  lease=$(git rev-parse FETCH_HEAD)
  if [ -f .pull_stamp ]; then
    # 只送出取回資料之後本工作寫過的檔案
    find pulse_data -type f -newer .pull_stamp -print0 | while IFS= read -r -d '' f; do
      mkdir -p ".datapush/$(dirname "$f")"; cp -p "$f" ".datapush/$f"
    done
  else
    cp -a pulse_data/. .datapush/pulse_data/
  fi
  python cloud/prune.py .datapush/pulse_data >/dev/null
  if LEASE="$lease" bash cloud/git_push_dir.sh .datapush data; then rm -rf .datapush; exit 0; fi
  echo "雲端 data 剛被其他工作更新，重新合併（第 $i 次）" >&2
  sleep $((i * 5))
done
rm -rf .datapush
echo "⚠ data 推送失敗，雲端保留原本的資料" >&2
exit 1
