#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""美股備援資料：S&P 1500（大型 500＋中型 400＋小型 600）的 Yahoo 財報。
SEC 抓不到時才用。Yahoo 通常只有約 4 個年度，所以需要 8–10 年紀錄的條件會標「缺資料」，不會當成符合。
輸出 guru_data/cache/us_yahoo.json.gz。用法：python -m guru.data.us_yahoo"""
from __future__ import annotations

import io
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pandas as pd
import requests

from .common import UA, load, save, yahoo_weekly

log = logging.getLogger("usy")
BUDGET = 55 * 60      # 秒
PACE = 1.6            # 每家公司平均至少隔幾秒，避免被 Yahoo 限流
WIKI = {"大型": "List_of_S%26P_500_companies", "中型": "List_of_S%26P_400_companies", "小型": "List_of_S%26P_600_companies"}
IS = {"rev": ["Total Revenue", "Operating Revenue"], "gp": ["Gross Profit"], "op": ["Operating Income", "Total Operating Income As Reported"],
      "ni": ["Net Income Common Stockholders", "Net Income"]}
BS = {"ta": ["Total Assets"], "tl": ["Total Liabilities Net Minority Interest"], "eq": ["Common Stock Equity", "Stockholders Equity"], "te": ["Total Equity Gross Minority Interest"],
      "ca": ["Current Assets"], "cl": ["Current Liabilities"], "gwi": ["Goodwill And Other Intangible Assets"], "gw": ["Goodwill"], "itg": ["Other Intangible Assets"],
      "cash": ["Cash And Cash Equivalents"], "sti": ["Other Short Term Investments"], "lti": ["Investments And Advances", "Long Term Equity Investment"], "inv": ["Inventory"],
      "ltdn": ["Long Term Debt"], "dc": ["Current Debt"], "td": ["Total Debt"], "shs": ["Ordinary Shares Number", "Share Issued"]}
CF = {"cfo": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], "capex": ["Capital Expenditure"], "da": ["Depreciation And Amortization", "Depreciation Amortization Depletion"],
      "div": ["Common Stock Dividend Paid", "Cash Dividends Paid"]}
# GICS 細產業 → 代表性 SIC 碼（讓各大師的產業規則能共用同一套代碼）；沒列到的就不特別分類
SIC = [("Payment", "7389"), ("Financial Exchanges", "7323"), ("Bank", "6020"), ("nsurance", "6311"), ("Asset Management", "6282"), ("Investment Banking", "6211"), ("Consumer Finance", "6141"),
       ("Mortgage", "6162"), ("Diversified Financial", "6199"), ("Multi-Sector Holdings", "6799"), ("REIT", "6798"), ("Real Estate", "6500"), ("Automobile Manufacturers", "3711"), ("Automotive Parts", "3714"),
       ("Airlines", "4512"), ("Marine Transportation", "4412"), ("Oil & Gas", "1311"), ("Coal", "1220"), ("Steel", "3310"), ("Gold", "1040"), ("Copper", "1000"), ("Silver", "1040"), ("Aluminum", "3334"),
       ("Metals", "1000"), ("Chemical", "2810"), ("Fertilizer", "2870"), ("Paper", "2600"), ("Forest", "2400"), ("Retail", "5300"), ("Merchandise", "5300"), ("Broadcasting", "4833"), ("Cable", "4841"),
       ("Publishing", "2711"), ("Movies", "7812"), ("Advertising", "7311"), ("Application Software", "7372"), ("Systems Software", "7372"), ("Semiconductor", "3674"), ("Technology Hardware", "3571"),
       ("Communications Equipment", "3576"), ("IT Consulting", "7373"), ("Interactive Media", "7370"), ("Internet Services", "7374")]


def sic_of(ind: str) -> str:
    return next((c for k, c in SIC if k in ind), "9999")


def universe() -> list[dict]:
    out, seen = [], set()
    for size, page in WIKI.items():
        r = requests.get(f"https://en.wikipedia.org/wiki/{page}", headers={"User-Agent": "tw-stock-board/1.0 (https://github.com/loveage520-prog/tw-stock-board)"}, timeout=60)
        r.raise_for_status()
        t = next(t for t in pd.read_html(io.StringIO(r.text)) if "Symbol" in t.columns and any("Sub-Industry" in str(c) for c in t.columns))
        sub = next(c for c in t.columns if "Sub-Industry" in str(c))
        name = "Security" if "Security" in t.columns else "Company"
        for x in t.to_dict("records"):
            s = str(x["Symbol"]).strip().replace(".", "-")
            if s in seen or s in ("GOOG", "FOX", "NWS"):
                continue
            seen.add(s)
            out.append({"t": s, "n": re.sub(r"\[\d+\]", "", str(x[name])).strip(), "ex": size, "ind": str(x[sub]), "sic": sic_of(str(x[sub]))})
        log.info("S&P %s：累計 %d 家", size, len(out))
    return out


def pick(df, cols: dict) -> dict:
    """{日期: {科目: 值}}"""
    out: dict = {}
    if df is None or getattr(df, "empty", True):
        return out
    for d in df.columns:
        row = {}
        for k, names in cols.items():
            for n in names:
                if n in df.index:
                    v = df.at[n, d]
                    if v == v and v is not None:
                        row[k] = float(v)
                        break
        out[f"{pd.Timestamp(d):%Y-%m-%d}"] = row
    return out


def fix_bs(r: dict) -> dict:
    if "gw" not in r and "gwi" in r:
        r["gw"] = r["gwi"]
    if "ltdn" not in r and "dc" not in r and "td" in r:
        r["ltdn"] = r["td"]
    if "ltdn" not in r and "td" not in r and "tl" in r:
        r["ltdn"] = 0.0          # Yahoo 有完整資產負債表但沒有任何負債科目＝沒有借款
    return r


def one(u: dict):
    import yfinance as yf
    for i in range(2):
        try:
            k = yf.Ticker(u["t"])
            inc, bal, cf = pick(k.income_stmt, IS), pick(k.balance_sheet, BS), pick(k.cashflow, CF)
            qb = pick(k.quarterly_balance_sheet, BS)
            ti = pick(k.ttm_income_stmt, IS)
            if not inc or not qb:
                raise ValueError("空白")
            fy = {}
            for e, v in inc.items():
                if v.get("ni") is None or v.get("rev") is None:
                    continue
                x = {**v, **fix_bs(bal.get(e, {})), **cf.get(e, {})}
                for z in ("capex", "div"):
                    if x.get(z) is not None:
                        x[z] = abs(x[z])
                if "cfo" in x and "capex" not in x:
                    x["capex"] = 0.0
                fy[e] = x
            qe = max(e for e, v in qb.items() if v.get("ta") is not None)
            q = fix_bs(qb[qe])
            return {**u, "cik": 0, "fy": fy, "q": q, "qe": qe, "ttm": ti[max(ti)] if ti else {}, "sh": q.get("shs"), "shd": qe, "dil": {}, "state": None, "etype": None}
        except Exception as e:  # noqa: BLE001
            err = str(e)
            time.sleep(4 * (i + 1) if "Too Many" not in err else 20)
    return u["t"] + "：" + err[:80]


def plan(uni: list, old: dict, fresh: str) -> list:
    """這次要抓誰：沒抓過的先抓，再抓最舊的；fresh 之後抓過的不重抓"""
    return sorted((u for u in uni if old.get(u["t"], {}).get("got", "") < fresh), key=lambda u: old.get(u["t"], {}).get("got", ""))


def keep(uni: list, old: dict, oldest: str = "") -> dict:
    """還在成分股裡的公司先留著上次的財報（太舊的不要），沒輪到更新也不會憑空消失"""
    return {u["t"]: old[u["t"]] for u in uni if u["t"] in old and old[u["t"]].get("got", "") >= oldest}


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    old = load("us_yahoo.json.gz")
    if old and datetime.now() - datetime.fromisoformat(old["built"]) < timedelta(days=5) and len(old["rows"]) > 1350:
        rows, built = old["rows"], old["built"]
    else:
        prev = {r["t"]: {"got": (old["built"] or "")[:10], **r} for r in (old or {}).get("rows", [])}
        try:
            uni = universe()
        except Exception as e:  # noqa: BLE001
            uni = []
            log.info("成分股名單抓不到：%s", str(e)[:120])
        if len(uni) < 1300:
            if not prev:
                raise SystemExit("沒有成分股名單，也沒有上次的資料")
            log.info("名單只有 %d 家，沿用上次的 %d 家", len(uni), len(prev))
            uni = [{k: r[k] for k in ("t", "n", "ex", "ind", "sic") if k in r} for r in prev.values()]
        # 分批抓、每批存檔；時間到就先收工，下次從沒抓到的接著抓
        part = {**prev, **load("us_yahoo_part.json.gz", {})}
        fresh, oldest = (f"{datetime.now() - timedelta(days=n):%Y-%m-%d}" for n in (5, 150))
        have = keep(uni, part, oldest)
        todo, bad, t0 = plan(uni, have, fresh), [], time.time()
        log.info("手上有 %d 家，這次要更新 %d 家", len(have), len(todo))
        for i in range(0, len(todo), 40):
            if time.time() - t0 > BUDGET:
                log.info("時間到，剩 %d 家下次再抓", len(todo) - i)
                break
            t1 = time.time()
            with ThreadPoolExecutor(3) as ex:
                got = list(ex.map(one, todo[i:i + 40]))
            for r in got:
                if isinstance(r, str):
                    bad.append(r)
                else:
                    have[r["t"]] = {**r, "got": f"{datetime.now():%Y-%m-%d}"}
            if i % 200 == 0:
                log.info("  %d / %d，失敗 %d，%.0f 秒", i + len(got), len(todo), len(bad), time.time() - t0)
                save("us_yahoo_part.json.gz", have)
            if sum(isinstance(r, str) for r in got) > 30:
                log.info("被限流，先停手，剩下的下次再抓：%s", got[0] if isinstance(got[0], str) else "")
                break
            time.sleep(max(0, PACE * len(got) - (time.time() - t1)))
        save("us_yahoo_part.json.gz", have)
        rows = list(have.values())
        built = datetime.now().isoformat(timespec="minutes")
        log.info("財報 %d 家，失敗 %d：%s", len(rows), len(bad), bad[:15])
    px = yahoo_weekly([r["t"] for r in rows] + ["^GSPC"], log)
    for r in rows:
        r["px"] = px.get(r["t"]) or r.get("px")
    idx = px.get("^GSPC") or ((old or {}).get("index") or {}).get("^GSPC")
    save("us_yahoo.json.gz", {"built": built, "src": "yahoo", "index": {"^GSPC": idx}, "rows": rows})
    if sum(1 for r in rows if r.get("px")) < len(rows) * .9:
        log.info("⚠ 只有 %d／%d 家有股價", sum(1 for r in rows if r.get("px")), len(rows))
    log.info("完成 %d 家", len(rows))


if __name__ == "__main__":
    main()
