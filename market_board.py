#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
成交值排行與漲跌停 market_board.py
==================================
上市＋上櫃全市場（普通股，不含 ETF、權證、興櫃）：
  ・成交值前 100 名
  ・漲停、跌停名單與家數（盤中另外列出「曾漲停但已打開」）
  ・上漲／下跌／平盤家數

用法：
    python market_board.py --auto     盤中：9:00～13:30 每 5 分鐘掃一次全市場，13:31 做收盤掃描後結束
    python market_board.py --once     立刻掃一次（盤中或收盤後都可以）
    python market_board.py --close    盤後：上市用證交所每日收盤行情（官方成交金額與漲跌停家數），
                                       上櫃用櫃買中心 OpenAPI；daily_job.py 會自動執行
    python market_board.py --demo     用模擬資料產生網頁，不連網路
    python market_board.py --probe    檢查證交所、櫃買中心資料是否正常

輸出：market_board.html（雙擊打開）、pulse_data\\board\\board_日期.json
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import random
import sys
import time
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
DATA = BASE / "pulse_data"
OUT_DIR = DATA / "board"
FLOW = DATA / "flow"
HTML_OUT = BASE / "market_board.html"
log = logging.getLogger("board")

SCAN_EVERY_MIN = 5
OPEN_T, CLOSE_T, FINAL_T = dtime(9, 0), dtime(13, 30), dtime(13, 31)
TOP_N = 100
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


# -----------------------------------------------------------------------------
# 小工具
# -----------------------------------------------------------------------------
def fnum(v) -> float:
    try:
        s = str(v).replace(",", "").strip()
        if s in ("", "-", "--", "---", "None", "nan", "除權息", "除權", "除息"):
            return math.nan
        return float(s)
    except (TypeError, ValueError):
        return math.nan


def ok(v: float) -> bool:
    return v == v and v is not None


def tick(p: float) -> float:
    """台股升降單位（普通股）"""
    if p < 10:
        return 0.01
    if p < 50:
        return 0.05
    if p < 100:
        return 0.1
    if p < 500:
        return 0.5
    if p < 1000:
        return 1.0
    return 5.0


def limit_prices(prev: float) -> tuple[float, float]:
    """依前一日收盤（參考價）推算漲停、跌停價（±10%，依升降單位取到可成交的價位）"""
    up_raw, dn_raw = prev * 1.1, prev * 0.9
    tu, td = tick(up_raw), tick(dn_raw)
    up = math.floor(up_raw / tu + 1e-9) * tu
    dn = math.ceil(dn_raw / td - 1e-9) * td
    return round(up, 2), round(dn, 2)


def load_universe() -> dict[str, dict]:
    """上市、上櫃普通股清單（沿用 sector_flow.py 快取的 FinMind 台股基本資料）"""
    files = sorted(FLOW.glob("stock_info_*.json"))
    if not files:
        raise RuntimeError("找不到 pulse_data\\flow\\stock_info_*.json，請先執行一次 sector_flow.py")
    d = json.loads(files[-1].read_text("utf-8"))
    cols = {k: (list(v.values()) if isinstance(v, dict) else v) for k, v in d.items()}
    out = {}
    for sid, nm, ty, ind in zip(cols["stock_id"], cols["stock_name"], cols["type"], cols["industry_category"]):
        sid = str(sid)
        if ty not in ("twse", "tpex") or len(sid) != 4 or not sid.isdigit() or sid.startswith("00"):  # 00 開頭為 ETF
            continue
        # 同一檔同時有上櫃、上市紀錄（上櫃轉上市）時，以上市為準
        if sid not in out or (ty == "twse" and out[sid]["m"] == "上櫃"):
            out[sid] = {"n": nm, "m": "上市" if ty == "twse" else "上櫃", "i": ind or out.get(sid, {}).get("i", "")}
    return out


OTC_ETF = ("00679B", "00687B", "00720B", "00725B", "00751B", "00772B", "00773B", "00795B", "00933B", "00937B")  # 成交較大的上櫃債券 ETF
ETF_ROWS: list[dict] = []  # 只給個股頁／搜尋／自選用；不算進漲跌家數、成交前 100、漲跌停


def load_etf(min_amt: float = 3e6) -> dict[str, dict]:
    """ETF 清單：最近一個交易日成交 300 萬元以上的上市 ETF，加上常見的上櫃債券 ETF"""
    files = sorted(FLOW.glob("stock_info_*.json"))
    if not files:
        return {}
    d = json.loads(files[-1].read_text("utf-8"))
    cols = {k: (list(v.values()) if isinstance(v, dict) else v) for k, v in d.items()}
    info = {str(c): (n, ty) for c, n, ty in zip(cols["stock_id"], cols["stock_name"], cols["type"]) if str(c).startswith("00")}
    out = {c: {"n": info[c][0], "m": "上櫃", "i": "ETF"} for c in OTC_ETF if c in info}
    mi = sorted(f for f in FLOW.glob("twse_MI_*.json") if f.stat().st_size > 1000)
    for t in (json.loads(mi[-1].read_text("utf-8")).get("tables", []) if mi else []):
        fs = t.get("fields") or []
        if "每日收盤行情" in (t.get("title") or "") and "證券代號" in fs:
            ic, iname, ia = fs.index("證券代號"), fs.index("證券名稱"), fs.index("成交金額")
            for r in t["data"]:
                c, a = r[ic].strip(), fnum(r[ia])
                if c.startswith("00") and ok(a) and a >= min_amt:
                    out[c] = {"n": r[iname].strip(), "m": "上市", "i": "ETF"}
    return out


def split_etf(rows: list[dict], etf: dict) -> list[dict]:
    """把 ETF 從全市場名單拿出來另外放，回傳只剩公司股票的名單"""
    ETF_ROWS[:] = [{**r, "m": "ETF"} for r in rows if r["c"] in etf]
    return [r for r in rows if r["c"] not in etf]


# -----------------------------------------------------------------------------
# 盤中：證交所基本市況報導（mis.twse.com.tw）
# -----------------------------------------------------------------------------
class Mis:
    URL = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp"

    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({**UA, "Referer": "https://mis.twse.com.tw/stock/index.jsp"})
        self.warm = False

    def query(self, chans: list[str], batch: int = 50, pause: float = 0.8) -> list[dict]:
        if not self.warm:
            try:
                self.s.get("https://mis.twse.com.tw/stock/index.jsp", timeout=10)
            except requests.RequestException:
                pass
            self.warm = True
        out = []
        for i in range(0, len(chans), batch):
            url = f"{self.URL}?ex_ch={'|'.join(chans[i:i + batch])}&json=1&delay=0&_={int(time.time() * 1000)}"
            for attempt in range(2):
                try:
                    r = self.s.get(url, timeout=15)
                    r.raise_for_status()
                    out += r.json().get("msgArray", [])
                    break
                except (requests.RequestException, ValueError) as e:
                    if attempt:
                        log.info("  第 %d 批查詢失敗：%s", i // batch + 1, e)
                    time.sleep(3)
            time.sleep(pause)
        return out


LAST_PX: dict[str, float] = {}  # 盤中連續掃描時記住每檔最後一次有效價格
BOOK: dict[str, list] = {}  # 最佳五檔：{代號: [賣價5, 賣量5, 買價5, 買量5]}（個股頁用）


def scan_intraday(uni: dict[str, dict]) -> dict:
    mis = Mis()
    etf = load_etf()
    uni = {**uni, **etf}
    chans = [f"{'tse' if v['m'] == '上市' else 'otc'}_{c}.tw" for c, v in uni.items()]
    t0 = time.time()
    rows, data_date = [], ""
    for m in mis.query(chans):
        c = m.get("c", "")
        if c not in uni:
            continue
        data_date = m.get("d", data_date)
        ref, up, dn = fnum(m.get("y")), fnum(m.get("u")), fnum(m.get("w"))
        o, h, l, z, v = fnum(m.get("o")), fnum(m.get("h")), fnum(m.get("l")), fnum(m.get("z")), fnum(m.get("v"))
        pos = lambda x: x == x and x is not None and x > 0  # noqa: E731  價格必須 > 0（市價單的委買賣價會是 0）
        o, h, l, z = (x if pos(x) else math.nan for x in (o, h, l, z))
        bids = [x for x in (fnum(x) for x in str(m.get("b", "")).split("_") if x) if pos(x)]
        asks = [x for x in (fnum(x) for x in str(m.get("a", "")).split("_") if x) if pos(x)]
        if not pos(z):  # 這 5 秒沒有成交：用最近一筆成交價（pz）／上次掃描價，並限制在目前最佳買賣價之間
            z = fnum(m.get("pz"))
            if not pos(z):
                z = LAST_PX.get(c, math.nan)
            if not pos(z):
                z = (bids[0] + asks[0]) / 2 if bids and asks else (bids or asks or [o])[0]
            # 漲停打開後，舊的漲停價不能再沿用：成交價不會高於最佳賣價、低於最佳買價
            if asks and pos(z):
                z = min(z, asks[0])
            if bids and pos(z):
                z = max(z, bids[0])
            if pos(z) and pos(h) and pos(l):
                z = min(max(z, l), h)  # 不會超出今天的高低點
        if not pos(z) or not ok(ref) or not ok(v) or v <= 0:
            continue
        LAST_PX[c] = z
        px = [x for x in (o, h, l, z) if pos(x)]
        amt = v * 1000 * (sum(px) / len(px))  # 張數 × 1000 股 × 當日均價（估計）
        at_up = ok(up) and z >= up - 1e-9
        at_dn = ok(dn) and z <= dn + 1e-9
        lock_up = at_up and not any(ok(a) for a in asks)          # 委賣掛光＝鎖漲停
        lock_dn = at_dn and not any(ok(b) for b in bids)          # 委買掛光＝鎖跌停
        touched_up = ok(up) and ok(h) and h >= up - 1e-9 and not at_up
        touched_dn = ok(dn) and ok(l) and l <= dn + 1e-9 and not at_dn
        mkt = {"tse": "上市", "otc": "上櫃"}.get(m.get("ex", ""))
        try:
            nums = lambda k: [fnum(x) for x in str(m.get(k, "")).split("_") if x]  # noqa: E731
            BOOK[c] = [[round(x, 2) for x in nums("a")], [int(x) for x in nums("f")], [round(x, 2) for x in nums("b")], [int(x) for x in nums("g")]]
        except (TypeError, ValueError):
            pass
        rows.append(row(c, uni[c], z, ref, amt, v, at_up, at_dn, lock_up, lock_dn, touched_up, touched_dn, mkt))
        rows[-1].update({"o": o if pos(o) else None, "h": h if pos(h) else None, "l": l if pos(l) else None})  # 技術線圖補今天 K 棒用
    rows = split_etf(rows, etf)
    log.info("全市場掃描 %d 檔、ETF %d 檔，耗時 %.0f 秒", len(rows), len(ETF_ROWS), time.time() - t0)
    if not data_date:
        raise RuntimeError("證交所沒有回傳資料（可能被暫時封鎖或網路問題）")
    d = datetime.strptime(data_date, "%Y%m%d").date()
    return build(rows, d, "盤中", datetime.now().strftime("%H:%M"), amount_note="估算", official=None)


def row(c, info, z, ref, amt, vol, at_up, at_dn, lock_up=None, lock_dn=None, t_up=False, t_dn=False, mkt=None) -> dict:
    return {"c": c, "n": info["n"], "m": mkt or info["m"], "i": info["i"], "p": round(z, 2),
            "ch": round(z / ref - 1, 5) if ref else 0.0, "a": round(amt / 1e8, 3), "v": int(vol),
            "U": bool(at_up), "D": bool(at_dn), "LU": lock_up, "LD": lock_dn, "TU": bool(t_up), "TD": bool(t_dn)}


# -----------------------------------------------------------------------------
# 盤後：證交所每日收盤行情（官方）＋櫃買中心 OpenAPI
# -----------------------------------------------------------------------------
def twse_mi(d: date) -> dict | None:
    f = FLOW / f"twse_MI_{d:%Y%m%d}.json"
    if f.exists() and f.stat().st_size > 1000:
        return json.loads(f.read_text("utf-8"))
    r = requests.get("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX",
                     params={"date": f"{d:%Y%m%d}", "type": "ALLBUT0999", "response": "json"}, headers=UA, timeout=30)
    r.raise_for_status()
    js = r.json()
    if js.get("stat") != "OK":
        return None
    FLOW.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(js, ensure_ascii=False), "utf-8")
    return js


def parse_twse(js: dict, uni: dict) -> tuple[list[dict], dict]:
    rows, official = [], {}
    for t in js.get("tables", []):
        title, fields = t.get("title") or "", t.get("fields") or []
        if "漲跌證券數合計" in title:
            for r in t.get("data", []):
                k, stock = r[0], r[2] if len(r) > 2 else ""
                n, lim = (stock.replace(",", "").replace(")", "").split("(") + [""])[:2]
                official[k[:2]] = {"n": int(fnum(n) or 0), "lim": int(fnum(lim)) if ok(fnum(lim)) else None}
        if "每日收盤行情" in title and "證券代號" in fields:
            ix = {f: i for i, f in enumerate(fields)}
            for r in t.get("data", []):
                c = r[ix["證券代號"]].strip()
                if c not in uni:
                    continue
                z, diff = fnum(r[ix["收盤價"]]), fnum(r[ix["漲跌價差"]])
                sign = r[ix["漲跌(+/-)"]]
                if not ok(z):
                    continue
                s = -1 if "-" in sign and "+" not in sign else (1 if "+" in sign else 0)
                ref = z - s * (diff if ok(diff) else 0)
                up, dn = limit_prices(ref) if ref > 0 else (math.nan, math.nan)
                amt, vol = fnum(r[ix["成交金額"]]), fnum(r[ix["成交股數"]]) / 1000
                if not ok(amt) or amt <= 0:
                    continue
                rows.append(row(c, uni[c], z, ref, amt, vol, z >= up - 1e-9, z <= dn + 1e-9, mkt="上市"))
                rows[-1].update({k: (fnum(r[ix[f]]) if f in ix and ok(fnum(r[ix[f]])) else None) for k, f in (("o", "開盤價"), ("h", "最高價"), ("l", "最低價"))})
    return rows, official


TPEX_URL = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"


def pick(r: dict, *keys):
    for k in keys:
        if k in r and str(r[k]).strip() not in ("", "-", "---"):
            return r[k]
    return None


def tpex_daily(d: date, uni: dict) -> list[dict] | None:
    r = requests.get(TPEX_URL, headers={**UA, "Accept": "application/json"}, timeout=30)
    r.raise_for_status()
    js = r.json()
    if not js:
        return None
    rd = str(pick(js[0], "Date", "date") or "")
    if rd and len(rd) == 7:  # 民國年 1151110
        rd_date = date(int(rd[:3]) + 1911, int(rd[3:5]), int(rd[5:7]))
        if rd_date != d:
            log.info("櫃買中心資料日期 %s，不是 %s，略過", rd_date, d)
            return None
    rows = []
    for x in js:
        c = str(pick(x, "SecuritiesCompanyCode", "Code", "代號") or "").strip()
        if c not in uni:
            continue
        z = fnum(pick(x, "Close", "收盤"))
        chg = fnum(pick(x, "Change", "漲跌"))
        amt = fnum(pick(x, "TransactionAmount", "TradingAmount", "成交金額(元)", "成交金額"))
        vol = fnum(pick(x, "TradingShares", "TradeVolume", "成交股數"))
        if not ok(z) or not ok(amt) or amt <= 0:
            continue
        ref = z - (chg if ok(chg) else 0)
        up, dn = limit_prices(ref) if ref > 0 else (math.nan, math.nan)
        rows.append(row(c, uni[c], z, ref, amt, vol / 1000 if ok(vol) else 0, z >= up - 1e-9, z <= dn + 1e-9, mkt="上櫃"))
        rows[-1].update({k: (fnum(pick(x, *fs)) if ok(fnum(pick(x, *fs))) else None) for k, fs in (("o", ("Open", "開盤")), ("h", ("High", "最高")), ("l", ("Low", "最低")))})
    return rows


def scan_close(uni: dict, d: date) -> dict:
    js = twse_mi(d)
    if not js:
        raise RuntimeError(f"證交所 {d} 沒有收盤行情（休市或尚未公布）")
    etf = load_etf()
    uni = {**uni, **etf}
    rows, official = parse_twse(js, uni)
    log.info("上市 %d 檔（證交所官方）", len(rows))
    otc = None
    for i in range(3):  # 櫃買中心偶爾回 5xx，隔一下再試
        try:
            otc = tpex_daily(d, uni)
            if otc:
                log.info("上櫃 %d 檔（櫃買中心）", len(otc))
            break
        except Exception as e:  # noqa: BLE001
            log.info("櫃買中心資料抓取失敗（第 %d 次）：%s", i + 1, e)
            if i < 2:
                time.sleep(15)
    note = "上市為證交所官方成交金額"
    if not otc:  # 改用今天 13:31 盤中收盤掃描的上櫃資料
        f = OUT_DIR / f"board_{d:%Y%m%d}.json"
        if f.exists():
            prev = json.loads(f.read_text("utf-8"))
            # 同一天的都能用：盤中最後一次掃描，或稍早那次收盤結果（以前只認盤中，第二次執行時上櫃會整批消失）
            otc = [r for r in prev.get("rows", []) if r["m"] == "上櫃"]
            if otc:
                log.info("上櫃改用今天稍早的資料 %d 檔（%s %s）", len(otc), prev.get("mode"), prev.get("at"))
                note += "、上櫃為櫃買中心官方成交金額" if "上櫃為櫃買中心" in prev.get("amount_note", "") else "；上櫃為收盤掃描估算值"
    else:
        note += "、上櫃為櫃買中心官方成交金額"
    rows = split_etf(rows + (otc or []), etf)
    log.info("公司股票 %d 檔、ETF %d 檔", len(rows), len(ETF_ROWS))
    return build(rows, d, "收盤", datetime.now().strftime("%H:%M"), amount_note=note, official=official)


# -----------------------------------------------------------------------------
# 彙總與輸出
# -----------------------------------------------------------------------------
def build(rows: list[dict], d: date, mode: str, at: str, amount_note: str, official: dict | None) -> dict:
    total = sum(r["a"] for r in rows)
    try:  # 本益比位階（pe_hist.py 每天盤後產生）：pe＝本益比、pv＝5 年位階
        pe = json.loads((BASE / "pulse_data" / "pe" / "web.json").read_text("utf-8"))["s"]
        for r in rows:
            x = pe.get(r["c"])
            if x:
                r["pe"], r["pv"] = x[0], x[3]
    except (OSError, ValueError, KeyError):
        pass
    top = sorted(rows, key=lambda r: -r["a"])[:TOP_N]
    for i, r in enumerate(top, 1):
        r["rk"] = i

    def cnt(m=None):
        rr = [r for r in rows if m is None or r["m"] == m]
        return {"up": sum(r["ch"] > 0 for r in rr), "dn": sum(r["ch"] < 0 for r in rr),
                "flat": sum(r["ch"] == 0 for r in rr), "U": sum(r["U"] for r in rr), "D": sum(r["D"] for r in rr),
                "TU": sum(r["TU"] for r in rr), "TD": sum(r["TD"] for r in rr),
                "amt": round(sum(r["a"] for r in rr), 1), "n": len(rr)}

    by_ind: dict[str, list] = {}
    for r in rows:
        if r["U"]:
            by_ind.setdefault(r["i"] or "其他", []).append(r["c"])
    return {
        "date": d.isoformat(), "mode": mode, "at": at, "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "amount_note": amount_note, "official": official,
        "count": {"all": cnt(), "上市": cnt("上市"), "上櫃": cnt("上櫃")},
        "top": top, "top_share": round(sum(r["a"] for r in top) / total, 4) if total else 0,
        "limit_up": sorted([r for r in rows if r["U"]], key=lambda r: -r["a"]),
        "limit_dn": sorted([r for r in rows if r["D"]], key=lambda r: -r["a"]),
        "opened_up": sorted([r for r in rows if r["TU"]], key=lambda r: -r["a"]),
        "opened_dn": sorted([r for r in rows if r["TD"]], key=lambda r: -r["a"]),
        "up_ind": sorted(by_ind.items(), key=lambda kv: -len(kv[1]))[:8],
        "rows": rows,
    }


def save(res: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    d = res["date"].replace("-", "")
    f = OUT_DIR / f"board_{d}.json"
    if res["mode"] == "收盤" or not f.exists() or json.loads(f.read_text("utf-8")).get("mode") != "收盤":
        f.write_text(json.dumps(res, ensure_ascii=False), "utf-8")
    (OUT_DIR / "latest.json").write_text(json.dumps({k: v for k, v in res.items() if k != "rows"}, ensure_ascii=False), "utf-8")
    for old in sorted(OUT_DIR.glob("board_*.json"))[:-20]:
        old.unlink(missing_ok=True)
    # 個股頁用：全市場即時報價（每 5 分鐘）＋最佳五檔
    try:  # 這次沒抓到的 ETF（重新產生網頁、或櫃買中心故障）沿用同一天已有的報價
        old = json.loads((OUT_DIR / "live.json").read_text("utf-8"))
        have = {r["c"] for r in ETF_ROWS}
        if old.get("d") == res["date"]:
            ETF_ROWS.extend(dict(zip(old["cols"], r)) for r in old["r"] if r[2] == "ETF" and r[0] not in have)
    except (OSError, ValueError, KeyError):
        pass
    live = {"t": res["at"], "d": res["date"], "mode": res["mode"], "cols": ["c", "n", "m", "i", "p", "ch", "o", "h", "l", "v", "a"],
            "r": [[r["c"], r["n"], r["m"], r["i"], r["p"], r["ch"], r.get("o"), r.get("h"), r.get("l"), r["v"], r["a"]] for r in res.get("rows", []) + ETF_ROWS],
            "book": BOOK if res["mode"] != "收盤" else {}}
    (OUT_DIR / "live.json").write_text(json.dumps(live, ensure_ascii=False, separators=(",", ":")), "utf-8")
    page = {k: v for k, v in res.items() if k != "rows"}
    tpl = (BASE / "market_board_template.html").read_text("utf-8")
    frag = tpl.replace("/*__DATA__*/null", json.dumps(page, ensure_ascii=False).replace("</", "<\\/"))  # 資料裡若有「</script>」也不會跳出 script（防 XSS）
    # 片段：手機版發布時會嵌進「盤中脈動」與「資金流向」頁面
    (BASE / "market_board_fragment.html").write_text(frag, "utf-8")
    HTML_OUT.write_text(
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>成交排行與漲跌停</title>\n'
        '<style>:root{--bg:#f4f5f7}@media (prefers-color-scheme:dark){:root{--bg:#0f1318}}'
        'body{margin:0;background:var(--bg)}.wrap{max-width:1180px;margin:0 auto;padding:14px 16px 28px}</style>\n'
        f'</head><body><div class="wrap">\n{frag}\n</div></body></html>\n', "utf-8")
    c = res["count"]["all"]
    log.info("%s %s｜漲停 %d、跌停 %d｜上漲 %d／下跌 %d｜前 100 名佔成交 %.0f%%｜→ %s",
             res["mode"], res["at"], c["U"], c["D"], c["up"], c["dn"], res["top_share"] * 100, HTML_OUT.name)


def demo(uni: dict | None) -> dict:
    rng = random.Random(11)
    names = list((uni or {}).items())[:1600] or [(f"{1101 + i}", {"n": f"示範{i}", "m": "上市" if i % 2 else "上櫃", "i": "示範業"}) for i in range(1600)]
    rows = []
    for c, info in names:
        ref = round(rng.uniform(15, 900), 1)
        chg = max(-0.1, min(0.1, rng.gauss(0.003, 0.03)))
        z = ref * (1 + chg)
        up, dn = limit_prices(ref)
        if rng.random() < 0.02:
            z = up
        elif rng.random() < 0.006:
            z = dn
        amt = math.exp(rng.gauss(17.5, 1.6))
        rows.append(row(c, info, z, ref, amt, amt / z / 1000, z >= up - 1e-9, z <= dn + 1e-9,
                        rng.random() < .7, rng.random() < .7, rng.random() < .01, rng.random() < .005))
    res = build(rows, date.today(), "盤中", datetime.now().strftime("%H:%M"), "示範資料", None)
    res["demo"] = True
    return res


def probe(uni: dict) -> None:
    print("1) 證交所盤中（mis.twse.com.tw）")
    try:
        m = Mis().query(["tse_2330.tw", "otc_6488.tw"])
        for x in m:
            print("   ", x.get("c"), x.get("n"), "現價", x.get("z"), "漲停", x.get("u"), "跌停", x.get("w"), "日期", x.get("d"))
    except Exception as e:  # noqa: BLE001
        print("   失敗：", e)
    print("2) 證交所每日收盤行情（MI_INDEX）")
    try:
        d = date.today()
        for _ in range(6):
            js = twse_mi(d)
            if js:
                rows, off = parse_twse(js, uni)
                print(f"    {d}：{len(rows)} 檔，官方家數 {off}")
                break
            d -= timedelta(days=1)
    except Exception as e:  # noqa: BLE001
        print("   失敗：", e)
    print("3) 櫃買中心 OpenAPI")
    try:
        r = requests.get(TPEX_URL, headers={**UA, "Accept": "application/json"}, timeout=30)
        js = r.json()
        print(f"    {len(js)} 筆，欄位：{list(js[0].keys()) if js else '空'}")
        if js:
            print("    第一筆：", js[0])
    except Exception as e:  # noqa: BLE001
        print("   失敗：", e)
    print("把以上畫面貼給 Claude，就能確認或修正欄位對應。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--close", action="store_true")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--date", help="--close 指定日期 YYYYMMDD（預設今天）")
    args = ap.parse_args()
    if sys.platform == "win32" and sys.stdout is not None:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
    handlers = [logging.FileHandler(DATA / "logs" / f"board_{date.today():%Y%m%d}.log", encoding="utf-8")]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S", handlers=handlers)

    if args.demo:
        try:
            uni = load_universe()
        except RuntimeError:
            uni = None
        save(demo(uni))
        return
    uni = load_universe()
    log.info("股票清單：上市 %d、上櫃 %d 檔", sum(v["m"] == "上市" for v in uni.values()), sum(v["m"] == "上櫃" for v in uni.values()))
    if args.probe:
        probe(uni)
        return
    if args.close:
        if args.date:
            save(scan_close(uni, datetime.strptime(args.date, "%Y%m%d").date()))
            return
        # 沒指定日期：從今天往前找最近一個有收盤行情的交易日（排程延遲到隔天或週末才執行時也能補上）
        d, err = date.today(), None
        for _ in range(6):
            if d.weekday() < 5:
                try:
                    save(scan_close(uni, d))
                    return
                except RuntimeError as e:
                    err = e
                    log.info("%s", e)
            d -= timedelta(days=1)
        raise err or RuntimeError("找不到收盤行情")
    if args.once or not args.auto:
        save(scan_intraday(uni))
        return

    # --auto：盤中迴圈
    if date.today().weekday() >= 5:
        log.info("週末休市，結束")
        return
    while datetime.now().time() < OPEN_T:
        time.sleep(20)
    last = None
    while True:
        now = datetime.now()
        if now.time() >= FINAL_T:
            log.info("收盤掃描")
            try:
                save(scan_intraday(uni))
            except Exception as e:  # noqa: BLE001
                log.info("收盤掃描失敗：%s", e)
            break
        slot = (now.hour * 60 + now.minute) // SCAN_EVERY_MIN
        if slot != last and now.time() < CLOSE_T:
            last = slot
            try:
                res = scan_intraday(uni)
                if res["date"] != date.today().isoformat() and now.time() >= dtime(9, 10):
                    log.info("證交所資料日期 %s 不是今天，判斷為休市，結束", res["date"])
                    return
                save(res)
            except Exception as e:  # noqa: BLE001
                log.info("掃描失敗：%s", e)
        time.sleep(15)
    log.info("結束")


if __name__ == "__main__":
    main()
