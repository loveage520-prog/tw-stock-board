#!/usr/bin/env bash
# 用法：git_push_dir.sh <資料夾> <分支>
# 把資料夾內容以「沒有歷史」的單一 commit 強制推到指定分支，避免 repo 越來越大
set -euo pipefail
src="$1"; branch="$2"
# 安全檢查：這幾個分支都是「整包覆蓋」，內容明顯不完整時寧可不推，也不要把好的資料蓋掉
# （2026-12-19 曾因讀取 data 分支失敗，只推了美股那一份，台股資料和網頁全部被洗掉）
n=$(find "$src" -type f | wc -l)
case "$branch" in
  data)
    if [ "$n" -lt 300 ] || [ ! -f "$src/pulse_data/_pages/sector_flow.html" ] || [ ! -f "$src/pulse_data/_pages/dashboard.html" ]; then
      echo "⚠ data 內容不完整（$n 個檔，或缺少盤後／盤中頁原始檔），這次不推送，保留雲端上原本的資料" >&2
      exit 1
    fi ;;
  gh-pages)
    for f in pulse.html index.html; do
      if [ ! -f "$src/$f" ]; then echo "⚠ 網站缺少 $f，這次不發布，保留目前的網站" >&2; exit 1; fi
    done ;;
  guru-data)
    if [ "$(find "$src/out" -name '*_tw.json' | wc -l)" -lt 5 ] || [ ! -s "$src/cache/tw_fin.json.gz" ]; then
      echo "⚠ 五大師篩網資料不完整，這次不推送，保留雲端上原本的資料" >&2; exit 1
    fi ;;
  kline)
    if [ "$n" -lt 100 ]; then echo "⚠ K 線資料只有 $n 個檔，這次不推送" >&2; exit 1; fi ;;
esac
tmp="$(mktemp -d)"
cp -a "$src"/. "$tmp"/
# kline 分支有兩個產生者：kline.py（日 K）和 pe_hist.py（f_*.json：位階、月營收）。
# 這次沒產生的檔案一律沿用雲端上的，避免只跑其中一個就把另一個洗掉（2027-01-01 發生過：個股的位階、營收全部不見）
if [ "$branch" = "kline" ]; then
  old="$(mktemp -d)"; git init -q "$old"
  if git -C "$old" fetch -q --depth 1 "${PUSH_URL:-https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git}" kline; then
    mkdir -p "$old/t"; git -C "$old" archive FETCH_HEAD | tar -x -C "$old/t"
    (cd "$old/t" && find . -type f) | while read -r f; do [ -e "$tmp/$f" ] || { mkdir -p "$tmp/$(dirname "$f")"; cp "$old/t/$f" "$tmp/$f"; }; done
  fi
  was=$(find "$old/t/k" -name 'f_*.json' 2>/dev/null | wc -l); new=$(find "$src/k" -name 'f_*.json' | wc -l)
  echo "位階／營收檔：雲端原有 $was 個，這次重算 $new 個"
  rm -rf "$old"
  m=$(find "$tmp/k" -name 'f_*.json' | wc -l)
  if [ "$m" -lt 1000 ]; then echo "⚠ 位階／營收檔只有 $m 個（應有約 2000 個），這次不推送 kline" >&2; exit 1; fi
fi
cd "$tmp"
git init -q
git checkout -q -b "$branch"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -A
git commit -qm "update $(TZ=Asia/Taipei date '+%Y-%m-%d %H:%M')" || exit 0
# LEASE＝合併時讀到的雲端版本：推送當下雲端若已被別的工作更新，就拒絕（由呼叫端重新合併再推），不會蓋掉對方
if [ -n "${LEASE:-}" ]; then
  git push -q --force-with-lease="$branch:$LEASE" "${PUSH_URL:-https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git}" "$branch"
else
  git push -qf "${PUSH_URL:-https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git}" "$branch"
fi
echo "已推送 $branch"
