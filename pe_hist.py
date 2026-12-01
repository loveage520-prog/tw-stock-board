#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
本益比位階 pe_hist.py（盤後 daily 執行；第一次用 --backfill 補 5 年）
=====================================================================
資料：證交所「個股日本益比、殖利率及股價淨值比」(BWIBBU_d)、櫃買中心「上櫃股票本益比」(peQryDate)
・每週取一天（該週最後一個交易日）存成歷史，最近一天每天更新
・本益比位階＝(目前本益比 − 期間平均) ÷ 標準差；五色帶＝平均 ±0.5、±1.5 個標準差
    < −1.5 便宜｜−1.5～−0.5 偏低｜−0.5～+0.5 合理｜+0.5～+1.5 偏高｜> +1.5 昂貴
・大盤本益比：上市公司「總市值 ÷ 總獲利」（股數用目前的實收資本額 ÷ 面額估算，虧損公司不計）
輸出：
    pulse_data/pe/hist.json.gz   歷史（快取）
    pulse_data/pe/web.json       網頁用：大盤、每檔目前位階
    kline_out/k/f_<代號>.json    每檔：本益比／淨值比週線、近四季 EPS（回推）、月營收（點個股時才讀）
用法：python pe_hist.py [--backfill N]   N＝這次最多補幾週（預設每天 8 週）
"""
from __future__ import annotations

import argparse
import gzip
import json
import logging
import math
import re
import statistics
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
OUT = BASE / "pulse_data" / "pe"
KOUT = BASE / "kline_out" / "k"
MOPS = BASE / "pulse_data" / "extra"
HIST = OUT / "hist.json.gz"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
YEARS = 5
log = logging.getLogger("pe")


def num(v):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


class Src:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(UA)
        self.n = 0

    def get(self, url):
        for i in range(3):
            try:
                self.n += 1
                r = self.s.get(url, timeout=30)
                time.sleep(3.2)  # 證交所查太快會被暫時封鎖
                return r.json()
            except Exception as e:  # noqa: BLE001
                log.info("  第 %d 次失敗：%s", i + 1, e)
                time.sleep(15 * (i + 1))
        return None

    def twse(self, d: date) -> dict | None:
        js = self.get(f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={d:%Y%m%d}&selectType=ALL&response=json")
        if not js or js.get("stat") != "OK" or not js.get("data"):
            return None
        f = js["fields"]
        ix = {k: f.index(k) for k in ("證券代號", "收盤價", "殖利率(%)", "本益比", "股價淨值比") if k in f}
        out = {}
        for r in js["data"]:
            c = str(r[ix["證券代號"]]).strip()
            if len(c) == 4 and c.isdigit():
                pe = num(r[ix["本益比"]])
                out[c] = [pe if pe and pe > 0 else None, num(r[ix["股價淨值比"]]), num(r[ix["殖利率(%)"]]),
                          num(r[ix["收盤價"]]) if "收盤價" in ix else None]
        return out

    def tpex(self, d: date) -> dict | None:
        js = self.get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date={d:%Y/%m/%d}&response=json")
        try:
            t = js["tables"][0]
            f, rows = t["fields"], t["data"]
        except (TypeError, KeyError, IndexError):
            return None
        if not rows:
            return None
        g = lambda name: next((i for i, x in enumerate(f) if name in x), None)  # noqa: E731
        ic, ipe, idps, idy, ipb = g("代號"), g("本益比"), g("每股股利"), g("殖利率"), g("淨值比")
        out = {}
        for r in rows:
            c = str(r[ic]).strip()
            if len(c) == 4 and c.isdigit():
                pe, dps, dy = num(r[ipe]), num(r[idps]), num(r[idy])
                px = round(dps / dy * 100, 2) if dps and dy else None  # 櫃買沒有收盤價：用 每股股利 ÷ 殖利率 回推
                out[c] = [pe if pe and pe > 0 else None, num(r[ipb]), dy, px]
        return out


def load_hist() -> dict:
    if HIST.exists():
        return json.loads(gzip.decompress(HIST.read_bytes()).decode("utf-8"))
    return {"days": {}}


def save_hist(h: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    HIST.write_bytes(gzip.compress(json.dumps(h, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))


def wk(ds: str) -> tuple:
    return date(int(ds[:4]), int(ds[4:6]), int(ds[6:])).isocalendar()[:2]


def fetch_day(src: Src, d: date) -> dict | None:
    a = src.twse(d)
    if not a:
        return None
    b = src.tpex(d) or {}
    return {"tw": a, "otc": b}


def add_day(h: dict, d: date, data: dict) -> None:
    ds = f"{d:%Y%m%d}"
    for k in [k for k in h["days"] if wk(k) == wk(ds) and k != ds]:  # 同一週只留最後一天
        if k < ds:
            del h["days"][k]
        else:
            return
    h["days"][ds] = data


def backfill(src: Src, h: dict, budget: int) -> int:
    """從最近往回補，每週一天；補到 5 年或用完這次的額度"""
    have = {wk(k) for k in h["days"]}
    today = date.today()
    fri = today - timedelta(days=(today.weekday() - 4) % 7 or 7)  # 上一個（已過的）週五
    n = 0
    tried = set(h.get("empty", []))
    while n < budget and fri > today - timedelta(days=365 * YEARS + 14):
        if fri.isocalendar()[:2] not in have and f"{fri:%Y%m%d}" not in tried:
            got = None
            for back in range(5):  # 週五休市就往前找
                d = fri - timedelta(days=back)
                got = fetch_day(src, d)
                n += 1
                if got:
                    add_day(h, d, got)
                    log.info("  補 %s：上市 %d、上櫃 %d 檔", d, len(got["tw"]), len(got["otc"]))
                    if len(h["days"]) % 20 == 0:  # 途中先存檔，工作逾時也不會白抓
                        save_hist(h)
                    break
            if not got:
                tried.add(f"{fri:%Y%m%d}")
        fri -= timedelta(days=7)
    h["empty"] = sorted(tried)
    return n


def shares() -> dict:
    """上市公司股數（實收資本額 ÷ 每股面額），算大盤本益比用"""
    f = OUT / "shares.json"
    if f.exists() and (datetime.now() - datetime.fromtimestamp(f.stat().st_mtime)).days < 1 and f.stat().st_size > 1000:
        return json.loads(f.read_text("utf-8"))
    old = json.loads(f.read_text("utf-8")) if f.exists() else {}
    try:
        js = requests.get("https://openapi.twse.com.tw/v1/opendata/t187ap03_L", headers=UA, timeout=60).json()
        out = {}
        for x in js:
            cap = num(x.get("實收資本額"))
            par = num((re.search(r"[\d.]+", x.get("普通股每股面額") or "") or [None])[0]) or 10
            if cap and par:
                out[str(x.get("公司代號")).strip()] = cap / par
        if len(out) > 500:
            f.write_text(json.dumps(out), "utf-8")
            return out
    except Exception as e:  # noqa: BLE001
        log.info("股數資料失敗：%s", e)
    return old


def stats(v: list) -> tuple | None:
    xs = [x for x in v if x is not None and 0 < x <= 300]
    if len(xs) < 26:
        return None
    m = statistics.fmean(xs)
    s = statistics.pstdev(xs)
    return (m, s, len(xs)) if s > 0 else None


def pos(now, st):
    return None if now is None or st is None else round((now - st[0]) / st[1], 2)


def r2(x, n=2):
    return None if x is None else round(x, n)


def build(h: dict, names: dict) -> None:
    days = sorted(h["days"])
    if not days:
        log.warning("沒有任何本益比資料")
        return
    last = days[-1]
    d5 = [d for d in days if d >= f"{int(last[:4]) - 5}{last[4:]}"]
    d3 = [d for d in days if d >= f"{int(last[:4]) - 3}{last[4:]}"]
    # 大盤（上市）市值加權本益比
    sh = shares()
    mk = []
    for d in d5:
        cap = earn = 0.0
        for c, (pe, pb, dy, px) in h["days"][d]["tw"].items():
            s = sh.get(c)
            if s and px and pe:
                cap += px * s
                earn += px * s / pe
        mk.append(round(cap / earn, 2) if earn else None)
    st5, st3 = stats(mk), stats(mk[-len(d3):])
    mkt = {"d": d5, "pe": mk, "now": mk[-1], "st5": [r2(x) for x in st5[:2]] if st5 else None,
           "st3": [r2(x) for x in st3[:2]] if st3 else None, "pos5": pos(mk[-1], st5), "pos3": pos(mk[-1], st3)}
    cur = {**h["days"][last]["otc"], **h["days"][last]["tw"]}
    s_out = {}
    KOUT.mkdir(parents=True, exist_ok=True)
    rev = revenue_hist()
    for c, (pe, pb, dy, px) in cur.items():
        mkey = "tw" if c in h["days"][last]["tw"] else "otc"
        ser = [h["days"][d][mkey].get(c) for d in d5]
        pes = [x[0] if x else None for x in ser]
        pbs = [x[1] if x else None for x in ser]
        a5, a3 = stats(pes), stats(pes[-len(d3):])
        b5, b3 = stats(pbs), stats(pbs[-len(d3):])
        s_out[c] = [pe, pb, dy, pos(pe, a5), pos(pe, a3), pos(pb, b5), pos(pb, b3), names.get(c, "")]
        eps = [r2(x[3] / x[0]) if x and x[0] and x[3] else None for x in ser]
        f = {"c": c, "n": names.get(c, ""), "d": d5, "pe": pes, "pb": pbs, "eps": eps, "dy": dy,
             "st": {"pe5": [r2(x) for x in a5[:2]] if a5 else None, "pe3": [r2(x) for x in a3[:2]] if a3 else None,
                    "pb5": [r2(x, 3) for x in b5[:2]] if b5 else None, "pb3": [r2(x, 3) for x in b3[:2]] if b3 else None},
             "rev": rev.get(c, [])}
        (KOUT / f"f_{c}.json").write_text(json.dumps(f, ensure_ascii=False, separators=(",", ":")), "utf-8")
    web = {"t": f"{datetime.now():%Y-%m-%d %H:%M}", "date": last, "weeks": len(d5), "mkt": mkt,
           "cols": ["pe", "pb", "dy", "pe5", "pe3", "pb5", "pb3", "n"], "s": s_out}
    (OUT / "web.json").write_text(json.dumps(web, ensure_ascii=False, separators=(",", ":")), "utf-8")
    log.info("本益比位階：%s，%d 週，%d 檔；大盤本益比 %s（5 年位階 %s）", last, len(d5), len(s_out), mkt["now"], mkt["pos5"])


def revenue_hist() -> dict:
    """月營收（千元）：沿用 extra_board.py 抓的公開資訊觀測站月報 → {代號: [[年月, 營收, 年增%], ...]}"""
    out: dict = {}
    for f in sorted(MOPS.glob("mops_*_*.json")):
        ym = f.stem.split("_")[-1]
        try:
            d = json.loads(f.read_text("utf-8"))
        except ValueError:
            continue
        for c, v in d.items():
            if v[1] is not None:
                out.setdefault(c, []).append([f"{ym[:4]}-{ym[4:]}", v[1], v[5]])
    for c in out:
        out[c] = sorted({x[0]: x for x in out[c]}.values())[-25:]
    return out


def names_map() -> dict:
    try:
        sys.path.insert(0, str(BASE))
        from market_board import load_universe
        return {c: v["n"] for c, v in load_universe().items()}
    except Exception:  # noqa: BLE001
        return {}


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", type=int, default=8)
    ap.add_argument("--build-only", action="store_true")
    a = ap.parse_args()
    h, src = load_hist(), Src()
    if not a.build_only:
        d = date.today()
        for _ in range(6):  # 今天（或最近一個交易日）
            if d.weekday() < 5:
                got = fetch_day(src, d)
                if got:
                    add_day(h, d, got)
                    log.info("最新 %s：上市 %d、上櫃 %d 檔", d, len(got["tw"]), len(got["otc"]))
                    break
            d -= timedelta(days=1)
        n = backfill(src, h, a.backfill)
        log.info("歷史：%d 週（這次補查 %d 次）", len(h["days"]), n)
        save_hist(h)
    build(h, names_map())


if __name__ == "__main__":
    main()
