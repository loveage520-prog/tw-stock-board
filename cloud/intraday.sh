#!/usr/bin/env bash
# 雲端盤中工作：盤中脈動（每分鐘）＋全市場成交排行與漲跌停（每 5 分鐘），每 5 分鐘更新一次網頁
set -uo pipefail
cd "$(dirname "$0")/.."
# GitHub 排程有時會延遲很久：收盤後才被排程叫起來就直接結束（手動執行不受影響）
if [ "${GITHUB_EVENT_NAME:-}" = "schedule" ] && [ "$(date +%H%M)" -gt 1335 ]; then
  echo "排程延遲到收盤後才啟動，略過"; exit 0
fi
python market_pulse.py --auto --no-browser &
P1=$!
python market_board.py --auto &
P2=$!
publish() {
  timeout 90 bash cloud/sync_site_src.sh
  [ -f stock_news.py ] && timeout 60 python stock_news.py >/dev/null 2>&1
  bash cloud/publish.sh
}
sleep 120
while kill -0 $P1 2>/dev/null || kill -0 $P2 2>/dev/null; do
  publish
  n=$(( ${n:-0} + 1 ))
  # 每 30 分鐘存一次資料：萬一中途被中斷，早上的紀錄不會全部不見（以前只在收盤後存一次）
  [ $(( n % 6 )) -eq 0 ] && { timeout 240 bash cloud/data_push.sh >/dev/null 2>&1 || echo "$(date '+%H:%M') 資料這次沒存成"; }
  sleep 300
done
publish
bash cloud/sync_site_src.sh
bash cloud/data_push.sh
