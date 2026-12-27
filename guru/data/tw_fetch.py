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

from .common import UA, load, num, save, yahoo_weekly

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


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-price", action="store_true")
    ap.add_argument("--no-mops", action="store_true")
    a = ap.parse_args()
    s = requests.Session()
    s.headers.update(UA)

    # 1. 公司基本資料（股數、產業、上市日期）
    base = {}
    for mk, url in (("上市", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"), ("上櫃", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O")):
        for x in s.get(url, timeout=90).json():
            c = str(x.get("公司代號") or x.get("SecuritiesCompanyCode")).strip()
            if re.fullmatch(r"[1-9]\d{3}", c):
                base[c] = {"n": (x.get("公司簡稱") or x.get("CompanyAbbreviation") or "").strip(), "m": mk,
                           "list": x.get("上市日期") or x.get("DateOfListing"),
                           "sh": num(x.get("已發行普通股數或TDR原股發行股數") or x.get("IssueShares"))}
    # 產業名稱＋最新月營收
    for url in ("https://openapi.twse.com.tw/v1/opendata/t187ap05_L", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O"):
        for x in s.get(url, timeout=90).json():
            c = str(x["公司代號"]).strip()
            if c in base:
                base[c]["ind"] = x["產業別"].strip()
    # 最新股價與估值
    for x in s.get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL", timeout=90).json():
        if x["Code"] in base:
            base[x["Code"]].update(px=num(x["ClosingPrice"]), pxd=x["Date"])
    for x in s.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes", timeout=90).json():
        if x["SecuritiesCompanyCode"] in base:
            base[x["SecuritiesCompanyCode"]].update(px=num(x["Close"]), pxd=x["Date"])
    for x in s.get("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL", timeout=90).json():
        if x["Code"] in base:
            base[x["Code"]].update(dy=num(x["DividendYield"]), pb=num(x["PBratio"]))
    for x in s.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis", timeout=90).json():
        if x["SecuritiesCompanyCode"] in base:
            base[x["SecuritiesCompanyCode"]].update(dy=num(x["YieldRatio"]), pb=num(x["PriceBookRatio"]))
    log.info("公司 %d 家，有股價 %d 家", len(base), sum(1 for v in base.values() if v.get("px")))
    save("tw_base.json.gz", base)

    # 2. 歷年財報（已抓過的年度不重抓）
    ly, lq = latest_quarter(date.today())
    last_fy = ly if lq == 4 else ly - 1
    want = [(y, 4) for y in range(last_fy - 9, last_fy + 1)]
    if lq != 4:
        want += [(ly, lq), (ly - 1, lq)]
    fin = load("tw_fin.json.gz", {})
    if not a.no_mops:
        for y, q in want:
            for kind in REPORTS:
                key = f"{kind}_{y}Q{q}"
                if key in fin and (y, q) != (ly, lq) and len(fin[key]) > 1300:
                    continue
                got = {}
                for tk in ("sii", "otc"):
                    got.update(mops(s, kind, tk, y, q))
                log.info("%s：%d 家", key, len(got))
                if len(got) >= len(fin.get(key, {})) * 0.9:
                    fin[key] = got
            save("tw_fin.json.gz", fin)
    fin["_want"] = [f"{y}Q{q}" for y, q in want]
    fin["_latest"] = [ly, lq, last_fy]
    save("tw_fin.json.gz", fin)

    # 3. 週線（還原分割）
    if not a.no_price:
        tk = {c + (".TW" if v["m"] == "上市" else ".TWO"): c for c, v in base.items()}
        px = yahoo_weekly(list(tk) + ["^TWII"], log)
        tk["^TWII"] = "^TWII"
        if len(px) > len(tk) * 0.5:
            save("tw_px.json.gz", {tk[t]: v for t, v in px.items()})


if __name__ == "__main__":
    main()
