#!/usr/bin/env bash
# 把目前 data 分支存成當天的備份標籤 data-YYYYMMDD（只留最近 14 天）
# 資料不完整時不備份，免得拿壞掉的版本蓋掉當天的好備份
set -uo pipefail
repo="${GITHUB_REPOSITORY}"
sha=$(gh api "repos/$repo/branches/data" --jq .commit.sha) || exit 0
n=$(gh api "repos/$repo/git/trees/$sha?recursive=1" --jq '[.tree[]|select(.type=="blob")]|length')
if [ "${n:-0}" -lt 300 ]; then echo "⚠ data 只有 $n 個檔，不備份"; exit 0; fi
tag="data-$(TZ=Asia/Taipei date +%Y%m%d)"
if gh api "repos/$repo/git/refs/tags/$tag" >/dev/null 2>&1; then
  gh api -X PATCH "repos/$repo/git/refs/tags/$tag" -f sha="$sha" -F force=true >/dev/null && echo "更新備份 $tag（$n 個檔）"
else
  gh api -X POST "repos/$repo/git/refs" -f ref="refs/tags/$tag" -f sha="$sha" >/dev/null && echo "建立備份 $tag（$n 個檔）"
fi
cut=$(TZ=Asia/Taipei date -d '-14 days' +%Y%m%d)
for t in $(gh api "repos/$repo/git/matching-refs/tags/data-" --jq '.[].ref' | sed 's#refs/tags/##'); do
  [ "${t#data-}" \< "$cut" ] && gh api -X DELETE "repos/$repo/git/refs/tags/$t" >/dev/null && echo "刪除舊備份 $t"
done
exit 0
