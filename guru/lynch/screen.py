# -*- coding: utf-8 -*-
"""彼得林區篩網：先分類，再用該類的規則。心法見專案文件「大師心法_4_彼得林區」。
六類各有各的買賣條件，絕不對所有股票套同一套門檻。"""
from guru.data.metrics import cagr, div, fx, mean, pct
from guru.engine import check

ID, NAME = "LYNCH", "彼得林區"
NOTE = "每檔都要寫下「兩分鐘故事」和故事失效條件。循環股在獲利谷底買、高峰賣，低本益比反而是警訊。"
ASK = ["兩分鐘內，我能說出它為什麼會賺更多錢嗎？", "它屬於哪一類？該類的賣出條件是什麼？", "資產負債表撐得過壞年頭嗎？", "成長還剩幾年空間？"]
SELL = {"快速成長": "成長故事結束，或本益比遠高於成長率", "穩定成長": "漲 30–50% 後換到同類未漲的", "緩慢成長": "漲 30–50%，或配息、基本面轉差",
        "景氣循環": "存貨堆積、獲利創高時賣", "轉機": "轉機完成後重新分類", "資產": "隱藏價值被市場發現"}
CYC_TW = {"航運業", "鋼鐵工業", "塑膠工業", "水泥工業", "造紙工業", "橡膠工業"}
CYC_US = ("10", "12", "13", "14", "24", "26", "29", "33", "44", "45")


def revenue_trend(c):
    """營收方向：台股用月營收（近 3 月對近 12 月），美股用近四季對上一年度。回傳（近期年增, 長期年增, 文字）"""
    r = {x[0]: x[1] for x in c["rev"]}
    s = l = None
    if r:                                   # 一律用「同一個月份對去年同月」，中間缺月不會錯位
        k = max(int(m[:4]) * 12 + int(m[4:]) - 1 for m in r)
        key = lambda i: f"{i // 12}{i % 12 + 1:02d}"  # noqa: E731
        prs = [(r[key(i)], r[key(i - 12)]) for i in range(k - 11, k + 1) if key(i) in r and key(i - 12) in r]
        near = [key(j) in r for i in range(k - 2, k + 1) for j in (i, i - 12)]
        if all(near) and len(prs) >= 10:
            s, l = div(sum(x for x, _ in prs[-3:]), sum(y for _, y in prs[-3:])), div(sum(x for x, _ in prs), sum(y for _, y in prs))
    if s is not None and l is not None:
        s, l = s - 1, l - 1
    else:
        rv = c["a"]["rev"]
        s = div(c["ttm"].get("rev"), rv[-1])
        l = div(rv[-1], rv[-2]) if len(rv) > 1 else None
        if s is None or l is None:
            return None, None, "資料不足"
        s, l = s - 1, l - 1
    return s, l, "加速" if s > l + 0.03 else "減速" if s < l - 0.03 else "持平"


def pe_now_vs_past(c):
    """目前本益比，以及近五年各年度末本益比的中位數"""
    px, a = c["px"] or {}, c["a"]
    now = div(c["mcap"], c["ttm"].get("ni") or a["ni"][-1])
    past = []
    for y, ni in list(zip(c["y"], a["ni"]))[-5:]:
        d = (y.replace("-", "") if "-" in y else y + "1231")
        i = max((k for k, x in enumerate(px.get("d", [])) if x <= d), default=None)
        if i is not None and ni and ni > 0:
            past.append(px["c"][i] * c["mcap"] / c["price"] / ni)
    past.sort()
    return (now if now and now > 0 else None), (past[len(past) // 2] if len(past) >= 3 else None)


def classify(c, cfg, g3):
    a, t = c["a"], c["ttm"]
    if (t.get("ni") or 0) < 0:
        return "轉機"
    m = [div(o, r) for o, r in zip(a["op"], a["rev"])]
    m = [x for x in m if x is not None]
    drop, peak = 0, None
    for x in m:
        peak = x if peak is None else max(peak, x)
        drop = max(drop, peak - x)
    named = c["sector"] in CYC_TW or c["code"] in cfg.get("cyclical_codes", []) if c["market"] == "TW" else c["sic"][:2] in CYC_US or c["sic"] in ("3711",)
    if named or (len(m) >= 6 and max(m) - min(m) > cfg["cyclical_margin_range"] and drop >= cfg["cyclical_margin_drop"]):
        return "景氣循環"
    if g3 is not None and g3 >= cfg["fast_growth"]:
        return "快速成長"
    if g3 is not None and g3 >= cfg["stalwart_growth"]:
        return "穩定成長"
    q = c["q"]
    if q.get("cash") is not None and q.get("debt") is not None:
        if q["cash"] + (q.get("sti") or 0) + (q.get("lti") or 0) - q["debt"] >= cfg["asset_cover"] * c["mcap"]:
            return "資產"
    return "緩慢成長"


def evaluate(c, cfg):
    if c["fin"] or len(c["y"]) < (4 if c.get("short") else 5):
        return None
    a, t, q = c["a"], c["ttm"], c["q"]
    ni = a["ni"]
    if t.get("ni") is None or ni[-1] is None:
        return None
    g3 = cagr(ni[-4], ni[-1], 3)
    kind = classify(c, cfg, g3)
    pe, pe_mid = pe_now_vs_past(c)
    peg = div(pe, min(g3, cfg["peg_growth_cap"]) * 100) if g3 and g3 > 0 else None
    s, l, rv = revenue_trend(c)
    lev = div(q.get("tl"), q.get("te") or q.get("eq")) if (q.get("te") or q.get("eq") or 0) > 0 else None
    de = div(q.get("debt"), q.get("eq")) if (q.get("eq") or 0) > 0 else None
    invg, rvg = (div(a["inv"][-1], a["inv"][-2]), div(a["rev"][-1], a["rev"][-2]))
    gap = invg - rvg if invg is not None and rvg is not None else None
    no_inv = c["enriched"] and a["inv"][-1] is None       # 已查過明細、確實沒有存貨科目
    inv_ok = True if no_inv else None if gap is None else gap <= cfg["inventory_gap"]
    ck, tgt, flags = [], None, []

    def debt(mx):
        if de is None and lev is not None and lev <= mx:
            return check("有息負債／權益", True, f"總負債才 {pct(lev, 0)}", f"≤ {mx:.0%}")
        return check("有息負債／權益", None if de is None else de <= mx, pct(de, 0), f"≤ {mx:.0%}")
    inv = check("存貨沒有跑得比營收快", inv_ok, "沒有存貨" if no_inv else "資料不足" if gap is None else f"差 {pct(gap, 0)}", "差距 ≤ 20 個百分點")
    lv = check("總負債／權益", None if q.get("tl") is None else lev is not None and lev <= cfg["leverage_max"], pct(lev, 0), "≤ 100%")
    if kind == "快速成長":
        r3 = cagr(a["rev"][-4], a["rev"][-1], 3)
        prof = sum(1 for x in ni[-5:] if x and x > 0)
        ck = [check("三年獲利成長", True, pct(g3, 0) + "／年", "≥ 20%"), check("營收也在成長", None if r3 is None else r3 >= cfg["fast_revenue_growth"], pct(r3, 0) + "／年", "≥ 10%"),
              check("近五年至少四年賺錢", prof >= 4, f"{prof} 年", "≥ 4 年"), check("近四季沒有退步", t["ni"] >= ni[-1], f"對上一年度 {pct(t['ni'] / ni[-1] - 1, 0)}", "≥ 0%"),
              debt(cfg["fast_debt_to_equity_max"]), inv, check("PEG", peg is not None and peg <= cfg["fast_peg_max"], fx(peg), "≤ 1.0", "price"),
              check("加分：PEG ≤ 0.5", peg is not None and peg <= 0.5, fx(peg), "≤ 0.5", "bonus")]
        tgt = c["price"] / peg * cfg["fast_peg_max"] if peg else None
        if g3 > cfg["unsustainable_growth"]:
            flags.append(f"成長率 {pct(g3, 0)} 難以持續，PEG 只用 30% 計算")
    elif kind == "穩定成長":
        ck = [check("三年獲利成長", True, pct(g3, 0) + "／年", "8–20%"), check("近四季沒有明顯退步", t["ni"] >= 0.95 * ni[-1], f"對上一年度 {pct(t['ni'] / ni[-1] - 1, 0)}", "≥ −5%"),
              debt(cfg["stalwart_debt_to_equity_max"]), inv, check("PEG", peg is not None and peg <= cfg["stalwart_peg_max"], fx(peg), "≤ 1.5", "price"),
              check("本益比低於自己五年中位", None if pe_mid is None else pe is not None and pe <= pe_mid, f"{fx(pe, 1)} 對 {fx(pe_mid, 1)}", "低於中位數", "price")]
        if peg:
            tgt = c["price"] / peg * cfg["stalwart_peg_max"]
            tgt = min(tgt, c["price"] / pe * pe_mid) if pe_mid else tgt
    elif kind == "景氣循環":
        w = (c["px"] or {}).get("c") or []
        pos = sum(1 for x in w if x < c["price"]) / len(w) if len(w) >= 200 else None
        low_profit = ni[-1] is not None and t["ni"] <= (mean(ni[-5:]) or 0)
        turn = None if s is None else (s > 0 and l is not None and s > l)
        ck = [check("總負債／權益", lv["ok"], lv["v"], lv["need"]), check("獲利仍在低檔", low_profit, f"近四季為五年平均的 {pct(div(t['ni'], mean(ni[-5:])), 0)}", "≤ 100%"),
              check("營收開始轉好", turn, rv if s is None else f"近期 {pct(s, 0)}、之前 {pct(l, 0)}", "近期年增 > 0 且高於之前"), inv,
              check("股價在五年低檔", None if pos is None else pos <= cfg["cyclical_pb_percentile"], "資料不足" if pos is None else f"五年位置 {pct(pos, 0)}", "最低 25%", "price")]
        flags.append("循環股不看 PEG；本益比低常是賣點")
    elif kind == "轉機":
        won = sum(1 for x in ni[:-1] if x and x > 0)
        cr = div(q.get("ca"), q.get("cl"))
        ck = [check("以前真的賺過錢", won >= cfg["turnaround_past_profit_years"], f"過去 {len(ni) - 1} 年中 {won} 年", "≥ 3 年，否則不叫轉機"),
              check("虧損正在縮小", t["ni"] > ni[-1] if ni[-1] < 0 else False, "是" if ni[-1] < t["ni"] else "否", "近四季虧損小於上一年度"), lv,
              check("短期還得起錢（流動比率）", None if cr is None else cr >= cfg["turnaround_current_ratio"], fx(cr), "≥ 1.5"),
              check("營收沒有崩", None if s is None else s > 0, rv if s is None else pct(s, 0), "> 0"), inv]
    elif kind == "資產":
        net = q["cash"] + (q.get("sti") or 0) + (q.get("lti") or 0) - q["debt"]
        ck = [check("淨現金與投資／市值", True, pct(net / c["mcap"], 0), "≥ 60%"), lv, check("近四季賺錢", t["ni"] > 0, "是" if t["ni"] > 0 else "否", "是")]
    else:
        good = sum(1 for x in ni if x and x > 0)
        ck = [check("年年賺錢", good >= len(ni) - 1, f"{len(ni)} 年中 {good} 年", "最多 1 年虧損"), check("近四季沒有明顯退步", t["ni"] >= 0.9 * ni[-1], f"對上一年度 {pct(div(t['ni'], ni[-1]) - 1 if ni[-1] else None, 0)}", "≥ −10%"),
              lv, check("盈餘夠付股利", (c["dy"] or 0) * c["mcap"] <= t["ni"], pct(div((c["dy"] or 0) * c["mcap"], t["ni"]), 0) + " 配發率", "≤ 100%"),
              check("殖利率", (c["dy"] or 0) >= cfg["slow_yield_min"], pct(c["dy"]), f"≥ {cfg['slow_yield_min']:.1%}", "price")]
        tgt = c["price"] * (c["dy"] or 0) / cfg["slow_yield_min"] or None
    m5 = mean(ni[-5:])
    if kind in ("快速成長", "穩定成長") and m5 and m5 > 0 and t["ni"] > cfg["peak_profit_ratio"] * m5:
        flags.insert(0, f"近四季獲利是五年平均的 {t['ni'] / m5:.1f} 倍，可能是景氣高峰而不是成長")
    order = ["快速成長", "穩定成長", "資產", "景氣循環", "轉機", "緩慢成長"].index(kind)
    return {"level": kind, "target": tgt, "sort": order * 100 + (peg if peg is not None and order < 2 else -(c["dy"] or 0) * 10), "checks": ck, "flags": flags + [f"賣出條件：{SELL[kind]}"],
            "show": {"三年獲利成長": g3, "本益比": pe, "PEG": peg if order < 2 else None, "營收動向": rv}}
