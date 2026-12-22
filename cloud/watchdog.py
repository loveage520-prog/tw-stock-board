#!/usr/bin/env python3
"""網站看門狗：由 health.yml 呼叫（cron-job.org 準時觸發，GitHub 排程當備援）。只用標準函式庫。

・該跑的工作沒在跑（沒啟動／卡在排隊）→ 重新啟動
・在跑但網站超過 STALE 分鐘沒更新（卡死）→ 取消後重新啟動
・網頁缺檔、資料不完整、有工作失敗 → 通知
全部正常就不發訊息。美股時段用紐約時間判斷，冬夏令自動切換；休市日讀網站 build.json 的 off。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TW, NY = ZoneInfo("Asia/Taipei"), ZoneInfo("America/New_York")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
STALE = 25      # 網站幾分鐘沒更新算卡住（正常 5 分鐘一次）
MAX_RUN = 350   # 執行超過這麼久的「in_progress」是 GitHub 的殘留紀錄，不算


def expected(now: datetime, off: dict) -> dict | None:
    """現在該有哪個工作在跑：{wf, name, since}；都不該跑回傳 None"""
    tw, ny = now.astimezone(TW), now.astimezone(NY)
    hm, nhm = tw.hour * 100 + tw.minute, ny.hour * 100 + ny.minute
    at = lambda h, m: tw.replace(hour=h, minute=m, second=0, microsecond=0)  # noqa: E731
    if tw.weekday() < 5 and str(tw.date()) not in off.get("tw", []) and 855 <= hm <= 1320:
        return {"wf": "intraday.yml", "name": "台股盤中", "since": at(8, 30), "live": True}
    if tw.weekday() < 5 and 1820 <= hm <= 2100:
        return {"wf": "daily.yml", "name": "盤後工作", "since": at(17, 50), "live": False}
    # 美股：台灣 21:35 起（21:25 觸發）到紐約 15:45；交易日看紐約日期
    if ny.weekday() < 5 and str(ny.date()) not in off.get("us", []) and (hm >= 2135 or hm < 600) and nhm <= 1545:
        return {"wf": "us.yml", "name": "美股盤中", "since": now - timedelta(minutes=40), "live": True}
    return None


def decide(job: dict, runs: list[dict], site_age: float, now: datetime) -> tuple[str, str, list[int]]:
    """回傳 (動作 ok/start/restart, 說明, 要取消的 run id)"""
    ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))  # noqa: E731
    age = lambda r: (now - ts(r["run_started_at"])).total_seconds() / 60  # noqa: E731
    act = [r for r in runs if r["status"] == "in_progress" and age(r) < MAX_RUN]
    if act:
        if job["live"] and site_age > STALE and min(age(r) for r in act) > STALE:
            return "restart", f"{job['name']}在跑但網站 {site_age:.0f} 分鐘沒更新，已取消並重新啟動", [r["id"] for r in act]
        return "ok", "", []
    if any(r["conclusion"] == "success" and ts(r["updated_at"]) >= job["since"] for r in runs):
        return "ok", "", []   # 剛正常結束（例如臨時休市），不重複啟動
    q = any(r["status"] in ("queued", "pending", "waiting") and age(r) < 720 for r in runs)
    return "start", f"{job['name']}{'卡在 GitHub 排隊沒開始跑' if q else '沒有在跑'}，已自動重新啟動", []


def gh(path: str, method: str = "GET", raw: bool = False, **body):
    cmd = ["gh", "api", "-X", method, f"repos/{REPO}/{path}"]
    if raw:
        cmd += ["-H", "Accept: application/vnd.github.raw"]
    for k, v in body.items():
        cmd += ["-f", f"{k}={v}"]
    for i in range(3):
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if p.returncode == 0:
            return json.loads(p.stdout) if p.stdout.strip() else {}
        if method != "GET":
            break
        time.sleep(3 * (i + 1))
    raise RuntimeError(p.stderr.strip()[:200])


def main() -> int:
    now, prob = datetime.now(timezone.utc), []
    pages = {x["path"] for x in gh("git/trees/gh-pages")["tree"]}
    prob += [f"網站少了 {f}（打開會找不到網頁）" for f in ("pulse.html", "index.html", "week.html", "ai.html", "chain.html") if f not in pages]
    n = sum(x["type"] == "blob" for x in gh("git/trees/data?recursive=1")["tree"])
    if n < 300:
        prob.append(f"data 資料只剩 {n} 個檔（正常約 900 多個），可用「還原資料」工作救回")
    since = (now - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = gh(f"actions/runs?created=>{since}&per_page=100")["workflow_runs"]
    fails = sorted({r["name"] for r in recent if r["conclusion"] in ("failure", "timed_out") and "健康檢查" not in r["name"]})
    if fails:
        prob.append("最近 6 小時有工作失敗：" + "、".join(fails))
    b = gh("contents/build.json?ref=gh-pages", raw=True)
    site_age = (now - datetime.fromisoformat(b["t"])).total_seconds() / 60
    job = expected(now, b.get("off") or {})
    if job:
        runs = gh(f"actions/workflows/{job['wf']}/runs?per_page=20")["workflow_runs"]
        act, why, kill = decide(job, runs, site_age, now)
        if act != "ok":
            try:
                for i in kill:
                    gh(f"actions/runs/{i}/cancel", "POST")
                if kill:
                    time.sleep(20)
                gh(f"actions/workflows/{job['wf']}/dispatches", "POST", ref="main")
            except RuntimeError as e:
                why = why.replace("已", "嘗試") + f"，但失敗了：{e}"
            prob.append(why)
    who = job["name"] if job else "目前沒有該跑的盤中工作"
    if not prob:
        print(f"全部正常（{who}；data {n} 個檔，網站 {site_age:.0f} 分鐘前更新）")
        return 0
    msg = "\n・".join([f"⚠️ 台美股網站健康檢查 {now.astimezone(TW):%m/%d %H:%M}", *prob]) + f"\nhttps://github.com/{REPO}/actions"
    print(msg)
    tok, chat = os.environ.get("TG_TOKEN"), os.environ.get("TG_CHAT")
    if tok and chat:
        try:
            urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage",
                                   urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode(), timeout=20)
        except Exception as e:  # noqa: BLE001
            print("Telegram 傳送失敗", type(e).__name__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
