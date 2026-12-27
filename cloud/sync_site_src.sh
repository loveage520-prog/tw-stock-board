#!/usr/bin/env bash
# 長時間執行的工作（台股盤中、美股盤中）每次更新網頁前執行：
# 1. 取回 main 分支最新的「網站產生程式與樣板」，盤中改了網頁不會被舊程式蓋掉
# 2. 取回 data 分支裡其他工作產生的資料（AI 營收），收盤推回資料時也不會把它洗掉
set -uo pipefail
cd "$(dirname "$0")/.."
if git fetch -q --depth 1 origin main 2>/dev/null; then
  # 全市場掃描程式在盤中是常駐的：main 上的版本改了就換成新版重新啟動（修正錯誤不用等到隔天）
  old_mb="$(cat market_board.py market_board_template.html 2>/dev/null | md5sum)"
  git checkout -q FETCH_HEAD -- market_board.py market_board_template.html 2>/dev/null || true
  if [ "$old_mb" != "$(cat market_board.py market_board_template.html | md5sum)" ] && pgrep -f "market_board.py --auto" >/dev/null; then
    pkill -f "market_board.py --auto"; sleep 2
    nohup setsid python market_board.py --auto >> market_board_restart.log 2>&1 &
    echo "$(date '+%H:%M') 全市場掃描已換成新版"
  fi
  for f in cloud/sync_site_src.sh cloud/publish.sh cloud/build_site.py publish_prep.py kchart.js site.js app.js stock.js stock_news.py cloud/ws.css cloud/app.css cloud/ds.css chain_data.json chain_template.html ai_template.html xiaoge_template.html trend_template.html guru_template.html week_template.html cloud/icons; do
    git checkout -q FETCH_HEAD -- "$f" 2>/dev/null || true
  done
fi
tmp="$(mktemp -d)"
if git fetch -q --depth 1 origin data 2>/dev/null && git archive FETCH_HEAD pulse_data/aifin 2>/dev/null | tar -x -C "$tmp" 2>/dev/null; then
  if [ -d "$tmp/pulse_data/aifin" ]; then rm -rf pulse_data/aifin; mv "$tmp/pulse_data/aifin" pulse_data/aifin; fi
fi
rm -rf "$tmp"
