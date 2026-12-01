#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
個股相關新聞 stock_news.py（盤中每 5 分鐘、盤後各跑一次，只要幾秒）
================================================================
從鉅亨網台股新聞列表抓最新新聞，依新聞標註的相關股票（TWS:代號）建立索引，保留 10 天。
輸出：pulse_data/snews/pool.json（累積）、pulse_data/snews/idx.json（網頁用）
"""
from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
OUT = BASE / "pulse_data" / "snews"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
CATS = [("tw_stock", 2), ("headline", 1), ("tw_quo", 1)]  # (分類, 頁數)
KEEP = 10 * 86400
PER = 12


def codes(x: dict) -> list[str]:
    out = []
    for m in x.get("market") or []:
        s = str(m.get("symbol", ""))
        if s.startswith("TWS:") or s.startswith("TWG:"):
            out.append(s.split(":")[1])
    for s in x.get("otherProduct") or []:
        if str(s).startswith(("TWS:", "TWG:")):
            out.append(str(s).split(":")[1])
    return sorted({c for c in out if re.fullmatch(r"\d{4,6}[A-Z]?", c)})


def fetch() -> list[dict]:
    items = []
    for cat, pages in CATS:
        for pg in range(1, pages + 1):
            try:
                js = requests.get(f"https://api.cnyes.com/media/api/v1/newslist/category/{cat}?limit=50&page={pg}", headers=UA, timeout=20).json()
            except Exception as e:  # noqa: BLE001
                print("鉅亨網", cat, "失敗：", e)
                break
            for x in js.get("items", {}).get("data", []):
                items.append({"id": x["newsId"], "t": html.unescape(x.get("title") or "").strip(), "ts": x.get("publishAt") or 0,
                              "s": re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", "", x.get("summary") or ""))).strip()[:140],
                              "c": codes(x), "k": (x.get("keyword") or [])[:6], "cat": cat})
            time.sleep(0.5)
    return items


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pf = OUT / "pool.json"
    pool = {str(x["id"]): x for x in (json.loads(pf.read_text("utf-8")) if pf.exists() else [])}
    for x in fetch():
        old = pool.get(str(x["id"]))
        if old:
            x["cat"] = old["cat"] if old["cat"] == "headline" else x["cat"]
        pool[str(x["id"])] = x
    now = time.time()
    keep = sorted((x for x in pool.values() if now - x["ts"] < KEEP), key=lambda x: -x["ts"])
    pf.write_text(json.dumps(keep, ensure_ascii=False, separators=(",", ":")), "utf-8")
    idx: dict[str, list] = {}
    for x in keep:
        for c in x["c"]:
            if len(idx.setdefault(c, [])) < PER:
                idx[c].append(x["id"])
    used = {i for v in idx.values() for i in v}
    mkt = [x["id"] for x in keep if x["cat"] == "headline"][:15]
    used |= set(mkt)
    news = {str(x["id"]): [x["ts"], x["t"], x["s"], x["c"]] for x in keep if x["id"] in used}
    (OUT / "idx.json").write_text(json.dumps({"t": int(now), "news": news, "s": idx, "mkt": mkt}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"個股新聞：{len(keep)} 則（{len(idx)} 檔有新聞）")


if __name__ == "__main__":
    main()
