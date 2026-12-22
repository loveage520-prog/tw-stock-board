#!/usr/bin/env bash
# 美股盤中工作：開盤前約一小時開始（盤前看期貨、匯率），每 5 分鐘更新「美股即時」分頁，收盤後產生收盤重點
# 開盤時間用紐約時間算，冬令（台灣 22:30）夏令（21:30）自動切換
# GitHub 單次最多跑 6 小時，所以分兩段：快到上限時自己叫起下一段接手（cron-job.org 03:00 那筆是備援）
set -uo pipefail
cd "$(dirname "$0")/.."
FRAGS="us_live_fragment.html us_flow_fragment.html"
publish() {
  timeout 90 bash cloud/sync_site_src.sh
  timeout 90 bash cloud/refresh_pages.sh $FRAGS
  bash cloud/publish.sh
}
save() { timeout 240 bash cloud/data_push_part.sh "us" "$FRAGS" >/dev/null 2>&1 || echo "$(date '+%H:%M') 資料這次沒存成，下次再存"; }
python us_live.py --wait
if [ $? -eq 2 ]; then
  echo "今天美股沒有盤或已收盤，只更新一次"
  timeout 300 python us_live.py --once; timeout 300 python us_flow.py; publish; save
  exit 0
fi
start=$(date +%s); n=0; bad=0
while true; do
  timeout 240 python us_live.py --once   # 抓資料卡住超過 4 分鐘就放棄這一次
  rc=$?
  if [ $rc -eq 0 ] || [ $rc -eq 3 ]; then bad=0; else bad=$((bad + 1)); echo "$(date '+%H:%M') 美股資料抓取失敗（代碼 $rc，連續 $bad 次）"; fi
  publish || bad=$((bad + 1))
  if [ $rc -eq 3 ]; then
    timeout 300 python us_flow.py; publish; save
    echo "美股已收盤，收盤重點完成"; exit 0
  fi
  used=$(( $(date +%s) - start )); n=$((n + 1))
  if [ "$used" -gt 20100 ] || [ "$bad" -ge 6 ]; then
    save
    echo "$([ "$bad" -ge 6 ] && echo 連續失敗，換一台重新開始 || echo 接近 6 小時上限，叫起下一段接手)"
    gh api -X POST "repos/$GITHUB_REPOSITORY/actions/workflows/us.yml/dispatches" -f ref=main -f "inputs[takeover]=yes" && exit 0
    exit 1
  fi
  # 每 15 分鐘存一次盤中紀錄；接近交接時每次都存，下一段接手才不會少一段
  if [ $((n % 3)) -eq 0 ] || [ "$used" -gt 18600 ]; then save; fi
  sleep 300
done
