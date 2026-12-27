# -*- coding: utf-8 -*-
"""把台股、美股兩種來源整理成同一種格式（只整理，不判斷好壞）

c = {market, board, code, name, sector, price, mcap, sh, liq, dy, listed_years, fin(金融業),
     y: [年度標籤，舊→新], a: {科目: [各年度值]}, ttm: {科目: 近四季}, q: {科目: 最新一季資產負債}, px: {d, c}, rev: [[年月, 營收, 年增%]], trend, flags}
金額：台股＝千元、美股＝美元；mcap 與該市場金額同單位。
"""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from .common import ROOT, load
from .metrics import cagr, div  # noqa: F401

FLOW_KEYS = ("rev", "gp", "op", "ni", "cfo", "capex", "da", "div")
STOCK_KEYS = ("ta", "tl", "eq", "te", "ca", "cl", "gw", "itg", "cash", "sti", "lti", "inv", "debt")


def days_of(s) -> int | None:
    """日期字串（西元或民國）→ 天數"""
    y = _years_since(s)
    return None if y is None else -round(y * 365.25)


def trend(px: dict | None) -> str | None:
    """外加的價格趨勢：40 週均線（約 200 日）。只顯示，不影響任何大師的結果"""
    c = (px or {}).get("c") or []
    if len(c) < 44:
        return None
    now, ago = sum(c[-40:]) / 40, sum(c[-44:-4]) / 40
    return "多頭" if c[-1] > now > ago else "空頭" if c[-1] < now < ago else "盤整"


def _rev_hist() -> dict:
    """月營收：主網站 data 分支已累積的公開資訊觀測站月報（有就用）"""
    import json
    out: dict = {}
    for base in (ROOT / "pulse_data" / "extra", ROOT / "guru_data" / "extra"):
        for f in sorted(base.glob("mops_*_*.json")):
            ym = f.stem.split("_")[-1]
            for c, v in json.loads(f.read_text("utf-8")).items():
                if v[1] is not None:
                    out.setdefault(c, {})[ym] = [v[1], v[5]]
    return {c: [[k, *v] for k, v in sorted(m.items())] for c, m in out.items()}


def _years_since(s) -> float | None:
    s = str(s or "").replace("/", "").replace("-", "").strip()
    try:
        y = int(s[:-4])
        y += 1911 if y < 1911 else 0
        return (date.today() - date(y, int(s[-4:-2]), int(s[-2:]))).days / 365.25
    except (ValueError, TypeError):
        return None


@lru_cache(None)
def load_companies(market: str):
    return _tw() if market == "TW" else _us()


def _tw():
    base, fin, pxs = load("tw_base.json.gz"), load("tw_fin.json.gz"), load("tw_px.json.gz", {})
    if not base or not fin:
        return [], {}
    enr, rev = load("tw_enrich.json.gz", {}), _rev_hist()
    ly, lq, fy = fin["_latest"]
    pds = [d for d in (days_of(v.get("pxd")) for v in base.values()) if d is not None]
    newest = max(pds, default=None)
    ys = list(range(fy - 9, fy + 1))
    G = lambda k, y, q, c: fin.get(f"{k}_{y}Q{q}", {}).get(c, {})  # noqa: E731
    out = []
    for c, b in base.items():
        sh, px = b.get("sh"), pxs.get(c)
        price = b.get("px") or (px["c"][-1] if px else None)
        cur_bs = G("bs", ly, lq, c)
        pd_ = days_of(b.get("pxd"))
        if newest is not None and pd_ is not None and newest - pd_ > 14:      # 停止交易兩週以上
            continue
        if not sh or not price or not cur_bs or b["n"].endswith("-DR") or "存託憑證" in b.get("ind", ""):
            continue
        a = {k: [] for k in FLOW_KEYS + STOCK_KEYS}
        e = enr.get(c, {})
        for y in ys:
            i, s, f = G("is", y, 4, c), G("bs", y, 4, c), G("cf", y, 4, c)
            x = (e.get("fy") or {}).get(str(y), {})
            for k in FLOW_KEYS + STOCK_KEYS:
                a[k].append(i.get(k, s.get(k, f.get(k, x.get(k)))))
        t = {}
        for k, rp in (("rev", "is"), ("gp", "is"), ("op", "is"), ("ni", "is"), ("cfo", "cf")):
            v0 = G(rp, fy, 4, c).get(k)
            if lq == 4:
                t[k] = v0
            else:
                v1, v2 = G(rp, ly, lq, c).get(k), G(rp, ly - 1, lq, c).get(k)
                t[k] = None if None in (v0, v1, v2) else v0 + v1 - v2
        q = {**(e.get("q") or {}), **{k: v for k, v in cur_bs.items() if k in STOCK_KEYS}}
        first = next((i for i, v in enumerate(a["ni"]) if v is not None), None)
        if first is None:
            continue
        a = {k: v[first:] for k, v in a.items()}
        flags = []
        if px and price and not 0.8 < px["c"][-1] / price < 1.25:
            flags.append("Yahoo 與交易所股價差距大，股價位置請人工核對")
        if b.get("pb") and cur_bs.get("eq") and cur_bs["eq"] > 0 and not 0.85 < price * sh / 1000 / cur_bs["eq"] / b["pb"] < 1.15:
            flags.append("股本近期有變動，淨值比與交易所公布值差距大，請人工核對")
        out.append({"market": "TW", "board": b["m"], "code": c, "name": b["n"], "sector": b.get("ind") or "未分類", "price": price, "sh": sh,
                    "mcap": price * sh / 1000, "liq": px["v"] * price if px and px.get("v") else None, "dy": (b.get("dy") or 0) / 100,
                    "listed_years": _years_since(b.get("list")), "fin": not cur_bs.get("g"), "y": [str(y) for y in ys[first:]], "a": a, "ttm": t, "q": q,
                    "px": px, "rev": rev.get(c, []), "trend": trend(px), "flags": flags, "enriched": c in enr, "qe": f"{ly}{lq * 3:02d}30"})
    idx = pxs.get("^TWII")
    return _finish(out, idx), {"asof": f"{ly} 年第 {lq} 季財報", "price_date": max((v["pxd"] for v in base.values() if v.get("pxd")), key=lambda d: days_of(d) or -10**9, default=None), "unit": "TWD_K", "src": "TW"}


def is_split(k: float) -> bool:
    """真正的分割比例：整數或 1.5 倍這類簡單比例（含反向分割）"""
    r = k if k >= 1 else 1 / k if k > 0 else 0
    return r >= 1.05 and any(abs(r * m - round(r * m)) < 0.005 for m in (1, 2, 4, 5))


def _debt(r: dict):
    """有息負債：總額優先；沒有總額就把長、短期相加；完全沒有相關科目回 None（不當成 0）"""
    short = r.get("dc")
    if short is None:
        xs = [r.get(k) for k in ("ltdc", "stb") if r.get(k) is not None]
        short = sum(xs) if xs else None
    if r.get("ltdn") is not None:
        return r["ltdn"] + (short or 0)
    if r.get("ltd") is not None:
        return max(r["ltd"] + (r.get("stb") or 0), short or 0)
    return short


def _norm_us(r: dict) -> dict:
    r = dict(r)
    if r.get("gp") is None and r.get("rev") is not None and r.get("cogs") is not None:
        r["gp"] = r["rev"] - r["cogs"]
    if r.get("da") is None and r.get("dep") is not None:
        r["da"] = r["dep"] + (r.get("amo") or 0)
    if r.get("te") is None:
        r["te"] = r.get("eq")
    if r.get("eq") is None:
        r["eq"] = r.get("te")
    if r.get("tl") is None and r.get("tle") is not None and r.get("te") is not None:
        r["tl"] = r["tle"] - r["te"]
    r["debt"] = _debt(r)
    return r


def _us():
    d = load("us.json.gz")                                # SEC 十年資料優先；沒有、或還沒抓完才用 Yahoo（約四年）
    if not d or sum(1 for r in d["rows"] if r.get("px") and r.get("sic")) < 1000:
        d = load("us_yahoo.json.gz") or d
    if not d:
        return [], {}
    short = d.get("src") == "yahoo"
    out = []
    for r in d["rows"]:
        px = r.get("px")
        if not px or not px["c"] or r.get("etype") not in (None, "operating"):
            continue
        if not short and not r.get("sic"):      # 沒有產業代碼就分不出銀行、保險，不能拿來篩
            continue
        ends = sorted(r["fy"])[-10:]
        if len(ends) < 3:
            continue
        yr = [_norm_us(r["fy"][e]) for e in ends]
        a = {k: [x.get(k) for x in yr] for k in FLOW_KEYS + STOCK_KEYS}
        q, t = _norm_us(r["q"]), _norm_us(r["ttm"])
        flags = []
        if short:
            from .us_yahoo import sic_of
            r["sic"], r["n"] = sic_of(r["ind"]), re.sub(r"\[\d+\]", "", r["n"]).strip()
        sh, shd, dil = r.get("sh"), r.get("shd"), r.get("dil") or {}
        if dil.get("v") and (not sh or (shd or "") < (dil.get("end") or "") or not 0.6 < sh / dil["v"] < 1.67):
            if sh and (shd or "") >= (dil.get("end") or ""):
                flags.append("封面股數與加權平均股數差距大，市值請人工核對")
            sh, shd = dil["v"], dil.get("end")   # 多重股權：用稀釋加權平均股數
        if not sh:
            continue
        spin = ""
        for sd, k in px.get("split", []):         # 申報後才分割：股數要跟著乘
            if not is_split(k):                   # 怪比例＝Yahoo 用來還原「分拆」的係數，不是股數變化
                spin = max(spin, sd)
            elif shd and sd > shd and k > 0:
                sh *= k
                flags.append(f"{sd} 股票分割，股數已調整")
        if r["t"] == "BRK-B":
            sh *= 1500 if sh < 5e6 else 1
        price = px["c"][-1]
        s = str(r.get("sic") or "")
        fin = s[:2] in ("60", "61", "62", "63", "64", "67") and s not in ("6794",)
        first = ends[0]
        out.append({"market": "US", "board": r["ex"], "code": r["t"], "name": r["n"], "sector": r.get("ind") or "未分類", "sic": s, "price": price, "sh": sh,
                    "mcap": price * sh, "liq": px["v"] * price if px.get("v") else None, "dy": (px.get("div12") or 0) / price if price else None,
                    "short": short, "listed_years": None if short else float(date.today().year - int(sorted(r["fy"])[0][:4]) + 1), "fin": fin, "y": ends, "a": a, "ttm": t, "q": q, "px": px, "rev": [],
                    "trend": trend(px), "flags": flags, "enriched": True, "first": first, "qe": r["qe"], "spin": spin})
    return _finish(out, d.get("index", {}).get("^GSPC")), {"asof": "S&P 1500，Yahoo 約 4 年財報（暫用）" if short else "SEC 最新 10-K／10-Q", "price_date": (lambda d: f"{d[:4]}/{d[4:6]}/{d[6:]} 當週" if d else None)(max((c["px"]["d"][-1] for c in out), default="")), "unit": "USD", "src": "US4" if short else "SEC"}


def _finish(cs: list, idx) -> list:
    """同業營收排名、大盤離一年高點的跌幅"""
    lastd = [days_of(x["px"]["d"][-1]) for x in cs if x.get("px") and x["px"].get("d")]
    if lastd:                                      # 股價停在一個月以前：停牌、下市或被併購
        cs = [x for x in cs if not (x.get("px") and x["px"].get("d")) or max(lastd) - days_of(x["px"]["d"][-1]) <= 28]
    for x in cs:                                   # 最新財報之後股價單週腰斬又不是分割：多半是分拆，財報還是分拆前的
        p, qe = x["px"] or {}, (x.get("qe") or "0").replace("-", "")
        d, v = p.get("d") or [], p.get("c") or []
        x["stale"] = any(d[i] > qe and v[i] < 0.6 * v[i - 1] for i in range(max(1, len(v) - 26), len(v))) if x.get("qe") else False
        if x.get("spin") and x["spin"].replace("-", "") > str(int(qe) - 100):   # 分拆日在最新財報前一個月之後
            x["stale"] = True
        if x["stale"]:
            x["flags"].append("近期疑似分拆，財報可能還是分拆前的數字，先不要相信便宜")
    c = (idx or {}).get("c") or []
    dd = c[-1] / max(c[-52:]) - 1 if len(c) > 30 else None
    groups: dict = {}
    for x in cs:
        x["mkt_dd"] = dd
        k = x["sector"] if x["market"] == "TW" else x["sic"][:3]
        groups.setdefault(k, []).append(x)
    if cs and cs[0]["market"] == "US":  # 三碼產業太小就併到兩碼
        g2: dict = {}
        for k, v in groups.items():
            g2.setdefault(k if len(v) >= 10 else k[:2] + "x", []).extend(v)
        groups = g2
    for v in groups.values():
        v.sort(key=lambda x: -(x["ttm"].get("rev") or x["a"]["rev"][-1] or 0))
        for i, x in enumerate(v):
            x["rank"], x["peers"] = i + 1, len(v)
    return cs
