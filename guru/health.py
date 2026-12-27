#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跑完後的健康檢查：結果有沒有更新、日期新不新、數字合不合理。
有問題就印出來、結束碼 1；有設 TG_TOKEN／TG_CHAT 時再傳一則 Telegram（和網站看門狗同一個管道）。全部正常不發訊息。
用法：python -m guru.health [額外的問題說明…]"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .data.common import OUT, load
from .run_all import GURUS

TW = timezone(timedelta(hours=8))


def age_days(s, now) -> float | None:
    """2026/12/21 當週、1151224（民國）、20261224 → 距今幾天"""
    d = "".join(x for x in str(s or "") if x.isdigit())
    if len(d) == 7:
        d = str(int(d[:3]) + 1911) + d[3:]
    try:
        return (now - datetime.strptime(d[:8], "%Y%m%d").replace(tzinfo=TW)).days
    except ValueError:
        return None


def problems(out=OUT, now=None, tw_notes=()) -> list[str]:
    now, bad = now or datetime.now(TW), [f"台股：{x}" for x in tw_notes]
    for m, label, low in (("tw", "台股", 1500), ("us", "美股", 1000)):
        for g in GURUS:
            f = out / f"{g}_{m}.json"
            if not f.exists():
                bad.append(f"{label} {g} 沒有結果檔")
                continue
            d = json.loads(f.read_text("utf-8"))
            built = (now - datetime.strptime(d["built"], "%Y-%m-%d %H:%M").replace(tzinfo=TW)).total_seconds() / 86400
            if built > 1:
                bad.append(f"{label} {d['name']} 這次沒有更新（上次 {d['built']}）")
            px = age_days(d["price_date"], now)
            if px is None or px > 14:      # 春節最長休市約 11 天
                bad.append(f"{label} {d['name']} 股價日期太舊：{d['price_date']}")
            if d["universe"] < low:
                bad.append(f"{label} {d['name']} 只有 {d['universe']} 家公司")
            if d.get("src") == "TW" and d.get("count", {}).get("pending", 0) > 60:
                bad.append(f"{label} {d['name']} 有 {d['count']['pending']} 檔缺明細，FinMind 可能沒補到")
    return list(dict.fromkeys(bad))


def main() -> int:
    bad = sys.argv[1:] + problems(tw_notes=load("tw_problems.json.gz", []))
    if not bad:
        print("五大師篩網健康檢查：全部正常")
        return 0
    msg = "⚠️ 五大師篩網有狀況（網站保留上次的好結果）\n・" + "\n・".join(bad[:12])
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
