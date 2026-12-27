#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台股第二階段：只替「初選沒被淘汰」的公司，向 FinMind 補折舊、資本支出、有息負債、存貨、現金、無形資產。
（公開資訊觀測站的彙總表沒有這些明細）用法：python -m guru.data.tw_enrich"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import date

import requests

from .common import OUT, load, save

log = logging.getLogger("enrich")
URL = "https://api.finmindtrade.com/api/v4/data"
DEBT = ("短期借款", "應付短期票券", "一年或一營業週期內到期長期負債", "一年內到期長期負債", "一年或一營業週期內到期長期借款", "應付公司債", "長期借款", "長期應付票據")


def rows(s, ds, code, start):
    for i in range(3):
        r = s.get(URL, params={"dataset": ds, "data_id": code, "start_date": start}, timeout=40)
        if r.status_code == 402:
            raise RuntimeError("FinMind 本小時額度用完")
        try:
            js = r.json()
            if js.get("status") == 200:
                time.sleep(0.35)
                return js["data"]
        except ValueError:
            pass
        time.sleep(4 * (i + 1))
    return []


def table(data) -> dict:
    out: dict = {}
    for x in data:
        if str(x["type"]).endswith("_per"):
            continue
        n = str(x.get("origin_name") or "").replace("（", "(").replace("）", ")").replace(" ", "").replace("　", "")
        out.setdefault(x["date"], {})[n] = x["value"]
    return out


def first(d, *names):
    for n in names:
        if n in d:
            return d[n]
    return None


def balance(d: dict) -> dict:
    k = lambda v: None if v is None else v / 1000  # noqa: E731  元→千元
    itg = first(d, "無形資產", "無形資產合計")
    return {"cash": k(first(d, "現金及約當現金")), "inv": k(first(d, "存貨", "存貨合計")), "gw": None, "itg": k(itg if itg is not None else 0),
            "debt": k(sum(d.get(n) or 0 for n in DEBT))}


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    need: dict = {}
    for f in OUT.glob("*_tw.json"):
        for r in json.loads(f.read_text("utf-8"))["rows"]:
            pr = {"pending": 0, "hit": 1, "manual": 1, "wait": 2}[r["st"]]
            need[r["c"]] = min(pr, need.get(r["c"], 9))
    old = load("tw_enrich.json.gz", {})
    cut = f"{date.fromordinal(date.today().toordinal() - 45)}"
    ly, lq, _ = load("tw_fin.json.gz", {}).get("_latest", [0, 4, 0])
    qd, week = f"{ly}-{lq * 3:02d}-{31 if lq in (1, 4) else 30}", f"{date.fromordinal(date.today().toordinal() - 6)}"
    miss = old.setdefault("_miss", {})        # 查過但沒有資料的公司：45 天內不重查，免得每次都佔掉額度

    def due(c):
        o = old.get(c, {})
        if miss.get(c, "") >= cut:
            return False
        return o.get("t", "") < cut or (o.get("qd", "") < qd and o["t"] < week)      # 太舊，或財報已換季
    todo = [c for c in sorted(need, key=lambda c: (need[c], c in old, old.get(c, {}).get("t", ""), c)) if due(c)]
    s = requests.Session()
    tok = os.environ.get("FINMIND_TOKEN", "")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    log.info("需要明細 %d 家，這次要查 %d 家（token：%s）", len(need), len(todo), "有" if tok else "無")
    start, n = f"{date.today().year - 11}-01-01", 0
    limit = 290 if tok else 145
    for c in todo[:limit]:
        try:
            cf, bs = table(rows(s, "TaiwanStockCashFlowsStatement", c, start)), table(rows(s, "TaiwanStockBalanceSheet", c, start))
        except (RuntimeError, requests.RequestException) as e:
            log.info("停止：%s", e)
            break
        if n == 0:
            for t in (cf, bs):
                if t:
                    log.info("欄位樣本 %s：%s", c, list(t[max(t)])[:70])
        if not cf or not bs:
            log.info("  %s 沒有資料", c)
            miss[c] = f"{date.today()}"
            continue
        fy = {}
        for d, v in cf.items():
            if d.endswith("12-31"):
                dep, amo = first(v, "折舊費用", "折舊"), first(v, "攤銷費用", "攤銷")
                cap = first(v, "取得不動產、廠房及設備", "取得不動產、廠房及設備價款", "購置不動產、廠房及設備")
                dv = first(v, "發放現金股利", "支付現金股利")
                fy.setdefault(d[:4], {}).update(da=None if dep is None else (dep + (amo or 0)) / 1000, capex=abs(cap) / 1000 if cap is not None else (0 if dep is not None else None),
                                               div=None if dv is None else abs(dv) / 1000)
        for d, v in bs.items():
            if d.endswith("12-31"):
                fy.setdefault(d[:4], {}).update(balance(v))
        old[c] = {"t": f"{date.today()}", "fy": fy, "q": balance(bs[max(bs)]), "qd": max(bs)}
        n += 1
        if n % 40 == 0:
            log.info("  已補 %d 家", n)
            save("tw_enrich.json.gz", old)
    save("tw_enrich.json.gz", old)
    log.info("完成：這次補 %d 家，累計 %d 家，還剩 %d 家下次補", n, len(old) - 1, max(0, len(todo) - n))


if __name__ == "__main__":
    main()
