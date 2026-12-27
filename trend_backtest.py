#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
穩健趨勢篩選的一年回測 trend_backtest.py（手動執行，結果存成 trend_backtest.json 給網頁顯示）
=====================================================================================
和每天的 trend_screen.py 用同一套計算。假設：
    ・收盤後出訊號，隔天開盤價買；隔天開盤就漲停（買不到）的不算
    ・收盤跌破停損（MA20 − 0.5×ATR，股價在 MA20 下的用 MA10）→ 隔天開盤賣；最多持有 20 個交易日
    ・同一檔持有中不重複買；來回成本 0.585%（手續費 0.1425%×2＋證交稅 0.3%），沒算滑價
已知限制：日 K 未還原除權息；歷史上的注意／處置股沒有排除；只含目前仍上市櫃的股票；期間只有一段行情；
    計分規則是看過同一段資料後才定的，所以真正的檢驗要看上線後的「上榜追蹤」。

用法：python trend_backtest.py --fetch   先補抓一年份三大法人（證交所、櫃買，約 25 分鐘，存 inst_hist/）
      python trend_backtest.py           計算
"""
from __future__ import annotations

import json
import sys
import time
import warnings

import numpy as np
import pandas as pd

import trend_screen as ts

warnings.filterwarnings("ignore")
HIST = ts.BASE / "inst_hist"
COST = 0.00585


def fetch(ix):
    import requests
    HIST.mkdir(exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
    for d in reversed(ix):
        for name, url in ((f"twse_T86_{d:%Y%m%d}.json", f"https://www.twse.com.tw/rwd/zh/fund/T86?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json"),
                          (f"tpex_insti_dailyTrade_{d:%Y%m%d}.json", f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={d:%Y/%m/%d}&response=json")):
            if (HIST / name).exists() or (ts.PD / "flow" / name).exists():
                continue
            try:
                (HIST / name).write_text(json.dumps(s.get(url, timeout=30).json(), ensure_ascii=False), "utf-8")
            except Exception as e:  # noqa: BLE001
                print(name, type(e).__name__)
            time.sleep(3.3)


def load_hist(ix, codes, mk):
    fo, tr = ts.load_inst(ix, codes, mk)
    old = ts.PD
    try:  # 同一個讀取函式，換資料夾再讀一次
        (HIST / "flow").mkdir(parents=True, exist_ok=True)
        for f in HIST.glob("*.json"):
            f.rename(HIST / "flow" / f.name)
        ts.PD = HIST
        f2, t2 = ts.load_inst(ix, codes, mk)
    finally:
        ts.PD = old
    return fo.combine_first(f2), tr.combine_first(t2)


def main():
    p, names, mk = ts.load_prices()
    o, c = p["o"], p["c"]
    if "--fetch" in sys.argv:
        return fetch(c.index)
    fo, tr = load_hist(c.index, list(c.columns), mk)
    x = ts.factors(p, fo, tr)
    R = ts.RULE
    med = x["ap"].where(x["liq"]).median(axis=1)
    up = x["ma20"] > x["ma20"].shift(5)
    base = x["liq"] & ((o.shift(-1) / c - 1) < 0.095) & x["ret60"].notna() & x["in10"].notna()
    days = c.index[base.sum(axis=1) > 20]
    days = days[days <= c.index[-21]]
    mid = days[len(days) // 2]
    q = base & (x["lim"] <= R["max_limit"]) & x["ap"].le(med, axis=0) & (c >= x["ma10"])
    s = (2 * (x["tr10"] >= R["trust_hi"]) + ((x["tr10"] >= R["trust_lo"]) & (x["tr10"] < R["trust_hi"]))
         + 2 * (x["in10"] >= R["inst_hi"]) + ((x["in10"] >= R["inst_lo"]) & (x["in10"] < R["inst_hi"])) + up)
    t = pd.Series(ts.js(ts.KDIR / "TAIEX.json")["c_"], index=pd.to_datetime(ts.js(ts.KDIR / "TAIEX.json")["d"])).reindex(c.index).ffill()
    above = t > t.rolling(20).mean()
    gate = pd.DataFrame({k: above for k in c.columns})
    stop = x["ma20"].where(c >= x["ma20"], x["ma10"]) - R["stop_atr"] * x["atr"]
    ov, cv, sv, ix = o.values, c.values, stop.values, c.index
    col = {k: j for j, k in enumerate(c.columns)}

    def sim(m, hold=20):
        m, out, busy = (m & base).loc[days], [], dict.fromkeys(c.columns, -1)
        for d in m.index:
            i = ix.get_loc(d)
            for k in m.columns[m.loc[d]]:
                j, e = col[k], ov[i + 1, col[k]]
                if busy[k] > i or not e > 0:
                    continue
                n, px = min(i + hold, len(ix) - 1), None
                for z in range(i + 1, min(i + 1 + hold, len(ix) - 1)):
                    if cv[z, j] < sv[i, j]:
                        n, px = z + 1, ov[z + 1, j]
                        break
                px = cv[n, j] if px is None else px
                if px == px:
                    out.append((d, px / e - 1 - COST))
                    busy[k] = n
        r = pd.DataFrame(out, columns=["d", "r"])

        def st(v):
            return {"n": len(v), "win": round((v > 0).mean() * 100, 1), "pf": round(v[v > 0].sum() / -v[v <= 0].sum(), 2), "avg": round(v.mean() * 100, 2)}
        return {**st(r.r), "worst": round(r.r.min() * 100, 1), "a": st(r.r[r.d <= mid]), "b": st(r.r[r.d > mid])}

    fw = (c.shift(-20) / o.shift(-1) - 1)
    pool = fw.where(base).mean(axis=1)

    def ex(m):
        d = fw.where(m & base).sub(pool, axis=0).loc[days].mean(axis=1) * 100
        return [round(d[d.index <= mid].mean(), 1), round(d[d.index > mid].mean(), 1)]
    burst = (x["volr"] >= R["s_vol"]) & (x["r"] > 0)
    sig = q & (s >= R["score_min"])
    res = {"from": f"{days[0]:%Y-%m-%d}", "mid": f"{mid:%Y-%m-%d}", "to": f"{days[-1]:%Y-%m-%d}", "days": len(days), "cost": COST,
           "sim": [["穩健候選（現行計分）", sim(sig)], ["只在大盤站上月線時買", sim(sig & gate)], ["大盤在月線下仍買", sim(sig & ~gate)],
                   ["整個股票池都買", sim(base)], ["爆量上漲就追", sim(burst)]],
           "fac": [["低波動", *ex(x["ap"].le(med, axis=0))], ["投信 10 日買超 ≥3%", *ex(q & (x["tr10"] >= 3))], ["法人 10 日買超 ≥10%", *ex(q & (x["in10"] >= 10))],
                   ["MA20 上彎", *ex(q & up)], ["20 日漲幅前 30%", *ex(q & (x["ret20"].where(x["liq"]).rank(axis=1, pct=True) >= 0.7))], ["爆量上漲", *ex(burst)]]}
    (ts.BASE / "trend_backtest.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    for n, r in res["sim"]:
        print(n, r)
    for f in res["fac"]:
        print(f)


if __name__ == "__main__":
    main()
