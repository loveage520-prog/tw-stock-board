#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""美股資料：美國證交會（SEC）XBRL 年報、季報＋Yahoo 週線
只收在 NYSE／Nasdaq 掛牌、申報 10-K、以美元列帳的公司（ADR 因換股比例與幣別不同，不納入）。
輸出 guru_data/cache/us.json.gz。金額單位：美元。
用法：python -m guru.data.us_fetch
"""
from __future__ import annotations

import json
import logging
import multiprocessing as mp
import re
import sys
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from .common import ROOT, load, save, yahoo_weekly

log = logging.getLogger("us")
SEC_UA = {"User-Agent": "tw-stock-board loveage520-prog@users.noreply.github.com", "Accept-Encoding": "gzip, deflate"}
TMP = ROOT / "guru_data" / "tmp"
FLOW = {  # 期間型科目
    "ni": ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
    "op": ["OperatingIncomeLoss"], "gp": ["GrossProfit"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsToAcquireOtherPropertyPlantAndEquipment",
              "PaymentsForCapitalImprovements", "PaymentsToAcquireOilAndGasPropertyAndEquipment"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortization", "DepreciationAmortizationAndOther"],
    "dep": ["Depreciation"], "amo": ["AmortizationOfIntangibleAssets"],
    "div": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"],
}
REV = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]          # 取最大（總額）
REV2 = ["RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet", "SalesRevenueServicesNet"]
INST = {  # 時點型科目
    "ta": ["Assets"], "tl": ["Liabilities"], "tle": ["LiabilitiesAndStockholdersEquity"], "ca": ["AssetsCurrent"], "cl": ["LiabilitiesCurrent"],
    "eq": ["StockholdersEquity"], "te": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "gw": ["Goodwill"], "itg": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "sti": ["MarketableSecuritiesCurrent", "ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "lti": ["MarketableSecuritiesNoncurrent", "LongTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent"],
    "inv": ["InventoryNet"],
    "ltd": ["LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
    "ltdn": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "SeniorNotesNoncurrent", "ConvertibleNotesPayableNoncurrent", "LongTermNotesPayable"],
    "ltdc": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "dc": ["DebtCurrent"], "stb": ["ShortTermBorrowings", "CommercialPaper", "OtherShortTermBorrowings"],
}
FORMS = ("10-K", "10-K/A", "10-KT", "10-Q", "10-Q/A")


def dd(s):
    return date.fromisoformat(s)


def facts(g: dict, tag: str, unit="USD") -> list:
    return [x for x in g.get(tag, {}).get("units", {}).get(unit, []) if x.get("form") in FORMS]


def flows(g: dict, tag: str, unit="USD") -> dict:
    """{(起, 迄): (值, 申報日)}，同一期間取最後申報的數字"""
    out = {}
    for x in facts(g, tag, unit):
        if "start" not in x:
            continue
        k = (x["start"], x["end"])
        if k not in out or x["filed"] >= out[k][1]:
            out[k] = (x["val"], x["filed"])
    return out


def insts(g: dict, tag: str) -> dict:
    out = {}
    for x in facts(g, tag):
        if x["end"] not in out or x["filed"] >= out[x["end"]][1]:
            out[x["end"]] = (x["val"], x["filed"])
    return out


def annual(fl: dict) -> dict:
    return {e: v for (s, e), (v, _) in fl.items() if 350 <= (dd(e) - dd(s)).days <= 380}


def ttm(fl: dict, fy_end: str, q_end: str):
    """近四季＝年度＋今年累計−去年同期累計；對不上就回 None"""
    if q_end == fy_end:
        return annual(fl).get(fy_end)
    fy = annual(fl).get(fy_end)
    fe, qe = dd(fy_end), dd(q_end)
    cur = [(s, e, v[0]) for (s, e), v in fl.items() if e == q_end and abs((dd(s) - fe).days - 1) <= 8]
    if fy is None or not cur:
        return None
    s, e, v = cur[0]
    n = (dd(e) - dd(s)).days
    for (s2, e2), v2 in fl.items():
        if abs((dd(e2) - (qe - timedelta(days=365))).days) <= 9 and abs((dd(e2) - dd(s2)).days - n) <= 9:
            return fy + v - v2[0]
    return None


def one(job):
    path, cik, tick, name, exch = job
    try:
        with zipfile.ZipFile(path) as z:
            js = json.loads(z.read(f"CIK{cik:010d}.json"))
    except (KeyError, ValueError):
        return None
    g = js.get("facts", {}).get("us-gaap", {})
    if not g:
        return None
    A, Q = {}, {}
    fl = {}
    for k, tags in FLOW.items():
        fl[k] = [flows(g, t) for t in tags]
    # 會計年度：以淨利的年度期間為準
    ends = sorted(set().union(*[annual(f) for f in fl["ni"]]) if fl["ni"] else [])
    # 同一家公司若改過年度，保留間隔約一年的序列
    keep = []
    for e in reversed(ends):
        if not keep or 340 <= (dd(keep[-1]) - dd(e)).days <= 390:
            keep.append(e)
    keep = keep[:12][::-1]
    if len(keep) < 3 or dd(keep[-1]) < date.today() - timedelta(days=460):
        return None
    ins = {k: [insts(g, t) for t in tags] for k, tags in INST.items()}
    bs_ends = [e for f in (ins["ta"]) for e in f]
    q_end = max(bs_ends) if bs_ends else keep[-1]
    if q_end < keep[-1]:
        q_end = keep[-1]
    rv, rv2 = [flows(g, t) for t in REV], [flows(g, t) for t in REV2]

    def pick(fs, end):
        for f in fs:
            v = annual(f).get(end)
            if v is not None:
                return v
        return None

    def pinst(fs, end):
        for f in fs:
            if end in f:
                return f[end][0]
        return None
    for e in keep:
        r = {k: pick(f, e) for k, f in fl.items()}
        xs = [v for v in (annual(f).get(e) for f in rv) if v is not None]
        r["rev"] = max(xs) if xs else pick(rv2, e)
        r.update({k: pinst(f, e) for k, f in ins.items()})
        A[e] = r
    Q = {k: pinst(f, q_end) for k, f in ins.items()}

    def pttm(fs):
        for f in fs:
            v = ttm(f, keep[-1], q_end)
            if v is not None:
                return v
        return None
    T = {k: pttm(f) for k, f in fl.items()}
    xs = [v for v in (ttm(f, keep[-1], q_end) for f in rv) if v is not None]
    T["rev"] = max(xs) if xs else pttm(rv2)
    # 股數：封面流通股數；多重股權公司沒有合計值，改用稀釋加權平均
    sh, shd = None, None
    dei = js["facts"].get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if dei:
        x = max(dei, key=lambda x: (x["filed"], x["end"]))
        sh, shd = x["val"], x["end"]
    dil = {}
    for t in ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"):
        f = flows(g, t, "shares")
        if f:
            k = max(f, key=lambda k: (k[1], k[0]))
            dil = {"v": f[k][0], "end": k[1]}
            break
    filed = max((x["filed"] for t in ("Assets", "NetIncomeLoss", "ProfitLoss") for x in facts(g, t)), default=None)
    clean = lambda d: {k: v for k, v in d.items() if v is not None}  # noqa: E731
    return {"t": tick, "n": name, "ex": exch, "cik": cik, "fy": {e: clean(v) for e, v in A.items()}, "q": clean(Q), "qe": q_end,
            "ttm": clean(T), "sh": sh, "shd": shd, "dil": dil, "filed": filed}


def sic(job):
    path, cik = job
    try:
        with zipfile.ZipFile(path) as z:
            js = json.loads(z.read(f"CIK{cik:010d}.json"))
        return cik, js.get("sic"), js.get("sicDescription"), js.get("stateOfIncorporation"), js.get("entityType")
    except (KeyError, ValueError):
        return cik, None, None, None, None


def download(url: str, dst: Path):
    if dst.exists() and dst.stat().st_size > 1e8:
        return
    with requests.get(url, headers=SEC_UA, stream=True, timeout=120) as r:
        r.raise_for_status()
        with dst.open("wb") as f:
            for b in r.iter_content(1 << 20):
                f.write(b)
    log.info("下載 %s：%.0f MB", dst.name, dst.stat().st_size / 1e6)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    TMP.mkdir(parents=True, exist_ok=True)
    old = load("us.json.gz")
    if old and "--force" not in sys.argv and datetime.now() - datetime.fromisoformat(old["built"]) < timedelta(days=5):
        px = yahoo_weekly([r["t"] for r in old["rows"]] + ["^GSPC"], log)   # 財報 5 天內抓過：只更新股價，不重複下載 SEC 大檔
        for r in old["rows"]:
            r["px"] = px.get(r["t"]) or r.get("px")
        if "^GSPC" in px:
            old["index"]["^GSPC"] = px["^GSPC"]
        save("us.json.gz", old)
        log.info("沿用 %s 的財報，股價已更新", old["built"])
        return
    for i in range(5):
        r = requests.get("https://www.sec.gov/files/company_tickers_exchange.json", headers=SEC_UA, timeout=60)
        if r.status_code == 200 and r.text.lstrip().startswith("{"):
            break
        txt = re.sub(r"<style.*?</style>|<script.*?</script>", " ", r.text, flags=re.S)
        log.info("SEC 回應 %s：%s", r.status_code, re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", txt))[:1500] if i == 0 else "仍受限")
        if i == 4:
            raise SystemExit("SEC 暫時限制這個網路位址，這次不更新美股，保留上次資料")
        time.sleep(11 * 60)   # SEC 規定：降到門檻以下、等 10 分鐘後才恢復
    js = r.json()
    f = js["fields"]
    uni = {}
    for r in js["data"]:
        x = dict(zip(f, r))
        t = str(x["ticker"])
        if x["exchange"] in ("NYSE", "Nasdaq") and x["cik"] not in uni and not re.search(r"-(P|W|U|R)[A-Z]*$|-WT", t):
            uni[x["cik"]] = (t, x["name"], x["exchange"])
    log.info("掛牌公司 %d 家", len(uni))
    cf = TMP / "companyfacts.zip"
    download("https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip", cf)
    with mp.Pool() as p:
        rows = [r for r in p.imap_unordered(one, [(str(cf), c, *v) for c, v in uni.items()], chunksize=20) if r]
    log.info("有近期 10-K 且可解析：%d 家", len(rows))
    cf.unlink()
    sf = TMP / "submissions.zip"
    download("https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip", sf)
    with mp.Pool() as p:
        sm = {c: x for c, *x in p.imap_unordered(sic, [(str(sf), r["cik"]) for r in rows], chunksize=20)}
    sf.unlink()
    for r in rows:
        r["sic"], r["ind"], r["state"], r["etype"] = sm.get(r["cik"], [None] * 4)
    px = yahoo_weekly([r["t"] for r in rows], log)
    for r in rows:
        r["px"] = px.get(r["t"])
    spx = yahoo_weekly(["^GSPC", "^TWII"], log)
    save("us.json.gz", {"built": datetime.now().isoformat(timespec="minutes"), "index": spx, "rows": sorted(rows, key=lambda r: r["t"])})
    log.info("完成：%d 家，有股價 %d 家", len(rows), sum(1 for r in rows if r["px"]))


if __name__ == "__main__":
    main()
