#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台股資料：公開資訊觀測站歷年財報彙總＋證交所／櫃買開放資料＋Yahoo 週線
輸出 guru_data/cache/tw_*.json.gz。金額單位：新台幣千元。
用法：python -m guru.data.tw_fetch [--no-price]
"""
from __future__ import annotations

import argparse
import io
import logging
import re
import time
from datetime import date

import pandas as pd
import requests

from .common import ROOT, UA, load, num, save, write_safe, yahoo_weekly

log = logging.getLogger("tw")
MOPS = "https://mopsov.twse.com.tw/mops/web/"
REPORTS = {"is": "ajax_t163sb04", "bs": "ajax_t163sb05", "cf": "ajax_t163sb20"}
FIELDS = {  # 依序找第一個有值的欄位（括號已統一成半形）
    "is": {"rev": ["營業收入", "淨收益", "收益", "收入"], "gp": ["營業毛利(毛損)淨額", "營業毛利(毛損)"], "op": ["營業利益(損失)", "營業利益"],
           "ni": ["淨利(淨損)歸屬於母公司業主", "淨利(損)歸屬於母公司業主", "本期淨利(淨損)", "本期稅後淨利(淨損)"], "eps": ["基本每股盈餘(元)"]},
    "bs": {"ta": ["資產總計", "資產總額"], "tl": ["負債總計", "負債總額"], "ca": ["流動資產"], "cl": ["流動負債"], "cap": ["股本"],
           "eq": ["歸屬於母公司業主之權益合計", "歸屬於母公司業主之權益", "歸屬於母公司業主權益合計", "權益總計", "權益總額"], "te": ["權益總計", "權益總額"], "bvps": ["每股參考淨值"]},
    "cf": {"cfo": ["營業活動之淨現金流入(流出)"], "cfi": ["投資活動之淨現金流入(流出)"], "cff": ["籌資活動之淨現金流入(流出)"]},
}


def norm(s) -> str:
    return re.sub(r"\s+", "", str(s)).replace("（", "(").replace("）", ")").replace("─", "-")


def parse(html: str, kind: str) -> dict:
    out = {}
    try:
        tables = pd.read_html(io.StringIO(html))
    except ValueError:
        return out
    for t in tables:
        t.columns = [norm(c[-1] if isinstance(c, tuple) else c) for c in t.columns]
        cc = next((c for c in t.columns if c in ("公司代號", "公司 代號")), None)
        if cc is None:
            continue
        general = "營業毛利(毛損)" in t.columns or "流動資產" in t.columns
        for rec in t.to_dict("records"):
            code = str(rec[cc]).strip().split(".")[0]
            if not re.fullmatch(r"[1-9]\d{3}", code):
                continue
            row = {}
            for k, names in FIELDS[kind].items():
                for n in names:
                    v = num(rec.get(n))
                    if v is not None:
                        row[k] = v
                        break
            if kind != "cf":
                row["g"] = 1 if general else 0   # 1＝一般業，0＝金融、證券、保險等
            out[code] = row
    return out


def mops(s: requests.Session, kind: str, typek: str, y: int, q: int) -> dict:
    data = {"encodeURIComponent": "1", "step": "1", "firstin": "1", "off": "1", "isQuery": "Y",
            "TYPEK": typek, "year": str(y - 1911), "season": f"{q:02d}"}
    for i in range(4):
        try:
            r = s.post(MOPS + REPORTS[kind], data=data, timeout=90)
            r.encoding = "utf-8"
            got = parse(r.text, kind)
            time.sleep(5)
            if len(got) > 100:
                return got
            log.info("  %s %s %dQ%d 只有 %d 家：%s", kind, typek, y, q, len(got), re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", r.text))[:120])
        except Exception as e:  # noqa: BLE001
            log.info("  %s %s %dQ%d 失敗：%s", kind, typek, y, q, str(e)[:120])
        time.sleep(20 * (i + 1))
    return {}


def latest_quarter(today: date) -> tuple[int, int]:
    """已過申報期限的最新一季（Q1 5/15、Q2 8/14、Q3 11/14、年報 3/31，各多留一天）"""
    y = today.year
    for (m, d), (yy, q) in (((11, 15), (y, 3)), ((8, 15), (y, 2)), ((5, 16), (y, 1)), ((4, 1), (y - 1, 4))):
        if today >= date(y, m, d):
            return yy, q
    return y - 1, 3


def prev_quarter(y: int, q: int) -> tuple[int, int]:
    return (y, q - 1) if q > 1 else (y - 1, 4)


def wanted(ly: int, lq: int) -> list:
    """要用到的報表：近 10 個年度，加上最新一季與去年同季（算近四季用）"""
    last_fy = ly if lq == 4 else ly - 1
    return [(y, 4) for y in range(last_fy - 9, last_fy + 1)] + ([(ly, lq), (ly - 1, lq)] if lq != 4 else [])


def usable_quarter(fin: dict, cands: list):
    """新一季要等大多數公司都有資料才換過去，不然會有一大批公司憑空消失；還不夠就沿用上一季"""
    most = max((len(v) for k, v in fin.items() if k.startswith("bs_")), default=0)
    for y, q in cands:
        if min(len(fin.get(f"{k}_{y}Q{q}", {})) for k in REPORTS) >= max(1000, most * .85):
            return y, q
    return None


def merge_base(new: dict, old: dict) -> dict:
    """公司清單明顯變少就不採用；個別公司這次缺的欄位沿用上次"""
    if len(new) < max(1, len(old) * .9):
        raise RuntimeError(f"公司清單只抓到 {len(new)} 家（上次 {len(old)} 家）")
    for c, v in new.items():
        o = old.get(c, {})
        if v.get("px") is None and o.get("px") is not None:
            v.update(px=o["px"], pxd=o.get("pxd"))
        for k in ("ind", "sh", "dy", "pb"):
            if v.get(k) is None and o.get(k) is not None:
                v[k] = o[k]
    return new


def api(s: requests.Session, url: str) -> list:
    """開放資料端點：失敗重試三次，還是不行就回空清單（缺的欄位會沿用上次）"""
    for i in range(3):
        try:
            r = s.get(url, timeout=90)
            r.raise_for_status()
            js = r.json()
            if isinstance(js, list) and js:
                return js
            log.info("  %s 回傳空白", url.rsplit("/", 1)[-1])
        except (requests.RequestException, ValueError) as e:
            log.info("  %s 失敗：%s", url.rsplit("/", 1)[-1], str(e)[:120])
        time.sleep(5 * (i + 1))
    return []


def sync_revenue(s: requests.Session, today: date, dst=ROOT / "guru_data" / "extra") -> int:
    """電腦版用：月營收從網站的 data 分支補齊（缺的月份，加上會更新的最近兩個月）。雲端版本來就有，不受影響"""
    n, k = 0, today.year * 12 + today.month - 2          # k＝上個月
    for i in range(26):
        y, m = (k - i) // 12, (k - i) % 12 + 1
        for kind in ("sii", "otc"):
            f = dst / f"mops_{kind}_{y}{m:02d}.json"
            if f.exists() and i > 1:
                continue
            try:
                r = s.get(f"https://raw.githubusercontent.com/loveage520-prog/tw-stock-board/data/pulse_data/extra/{f.name}", timeout=30)
                if r.status_code == 200 and isinstance(r.json(), dict) and r.json():
                    write_safe(f, r.content)
                    n += 1
            except (requests.RequestException, ValueError) as e:
                log.info("  月營收 %s 失敗：%s", f.name, str(e)[:80])
    return n


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-price", action="store_true")
    ap.add_argument("--no-mops", action="store_true")
    a = ap.parse_args()
    s = requests.Session()
    s.headers.update(UA)

    log.info("月營收更新 %d 個檔", sync_revenue(s, date.today()))
    # 1. 公司基本資料（股數、產業、上市日期）
    base = {}
    for mk, url in (("上市", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"), ("上櫃", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O")):
        for x in api(s, url):
            c = str(x.get("公司代號") or x.get("SecuritiesCompanyCode")).strip()
            if re.fullmatch(r"[1-9]\d{3}", c):
                base[c] = {"n": (x.get("公司簡稱") or x.get("CompanyAbbreviation") or "").strip(), "m": mk,
                           "list": x.get("上市日期") or x.get("DateOfListing"),
                           "sh": num(x.get("已發行普通股數或TDR原股發行股數") or x.get("IssueShares"))}
    # 產業名稱＋最新月營收
    for url in ("https://openapi.twse.com.tw/v1/opendata/t187ap05_L", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O"):
        for x in api(s, url):
            c = str(x["公司代號"]).strip()
            if c in base:
                base[c]["ind"] = x["產業別"].strip()
    # 最新股價與估值
    for x in api(s, "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"):
        if x["Code"] in base:
            base[x["Code"]].update(px=num(x["ClosingPrice"]), pxd=x["Date"])
    for x in api(s, "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes"):
        if x["SecuritiesCompanyCode"] in base:
            base[x["SecuritiesCompanyCode"]].update(px=num(x["Close"]), pxd=x["Date"])
    for x in api(s, "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL"):
        if x["Code"] in base:
            base[x["Code"]].update(dy=num(x["DividendYield"]), pb=num(x["PBratio"]))
    for x in api(s, "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis"):
        if x["SecuritiesCompanyCode"] in base:
            base[x["SecuritiesCompanyCode"]].update(dy=num(x["YieldRatio"]), pb=num(x["PriceBookRatio"]))
    log.info("公司 %d 家，有股價 %d 家", len(base), sum(1 for v in base.values() if v.get("px")))
    problems, old = [], load("tw_base.json.gz", {})
    if sum(1 for v in base.values() if v.get("px")) < len(base) * .8:
        problems.append("交易所股價沒抓齊，缺的沿用上次")
    try:
        base = merge_base(base, old)
        save("tw_base.json.gz", base)
    except RuntimeError as e:
        problems.append(f"{e}，沿用上次")
        base = old
    if not base:
        raise SystemExit("沒有公司清單，也沒有上次的資料可用")

    # 2. 歷年財報（已抓過的年度不重抓）
    ly, lq = latest_quarter(date.today())
    fin = load("tw_fin.json.gz", {})

    def grab(want):
        for y, q in want:
            for kind in REPORTS:
                key = f"{kind}_{y}Q{q}"
                if key in fin and (y, q) != (ly, lq) and len(fin[key]) > 1300:
                    continue
                got = {}
                for tk in ("sii", "otc"):
                    got.update(mops(s, kind, tk, y, q))
                log.info("%s：%d 家", key, len(got))
                fin[key] = {**fin.get(key, {}), **got}      # 只增補、不刪掉已經有的公司
            save("tw_fin.json.gz", fin)
    cands = [(ly, lq), prev_quarter(ly, lq)]
    if not a.no_mops:
        grab(wanted(*cands[0]))
        if usable_quarter(fin, cands[:1]) is None:
            grab(wanted(*cands[1]))
    use = usable_quarter(fin, cands)
    if use is None:
        problems.append("財報彙總抓不到，沿用上次的季別")
    else:
        if use != cands[0]:
            problems.append(f"{ly} 年第 {lq} 季財報還沒抓齊，先用 {use[0]} 年第 {use[1]} 季")
        ly, lq = use
        fin["_latest"] = [ly, lq, ly if lq == 4 else ly - 1]
        save("tw_fin.json.gz", fin)
    if "_latest" not in fin:
        raise SystemExit("沒有任何一季財報可用")

    # 3. 週線（還原分割）
    if not a.no_price:
        tk = {c + (".TW" if v["m"] == "上市" else ".TWO"): c for c, v in base.items()}
        px = yahoo_weekly(list(tk) + ["^TWII"], log)
        tk["^TWII"] = "^TWII"
        if len(px) < len(tk) * .9:
            problems.append(f"Yahoo 週線只抓到 {len(px)}／{len(tk)}，缺的沿用上次")
        save("tw_px.json.gz", {**{c: v for c, v in load("tw_px.json.gz", {}).items() if c in base or c == "^TWII"}, **{tk[t]: v for t, v in px.items()}})
    save("tw_problems.json.gz", problems)
    for x in problems:
        log.info("⚠ %s", x)


if __name__ == "__main__":
    main()
