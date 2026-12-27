# -*- coding: utf-8 -*-
"""坦伯頓篩網：優質股遇到極度悲觀。心法見專案文件「大師心法_3_坦伯頓」。
「等價格」名單就是他的願望清單：好公司先算好目標價，跌到才買。"""
from guru.data.metrics import div, fx, mean, pct
from guru.engine import check

ID, NAME = "TEMPLETON", "坦伯頓"
NOTE = "「等價格」就是願望清單，跌到目標價再買。單一產業不超過 25%。只做一個國家就失去他跨國分散的保護。"
ASK = ["現在是誰在急著賣？為什麼？", "這是暫時的壞消息，還是產品已經過時？", "它在產業裡真的是領導者嗎？", "我是不是正在說「這次不一樣」？"]


def evaluate(c, cfg):
    if c["fin"]:
        return None
    a, q = c["a"], c["q"]
    op, ni = a["op"][-5:], a["ni"][-5:]
    short = c.get("short") and len(ni) == 4
    if len(ni) < 5 and not short:
        return None
    pos, miss = sum(1 for x in op if x is not None and x > 0), sum(1 for x in op if x is None)
    need = cfg["op_positive_years"]
    op_ok = True if pos >= need else None if pos + miss >= need else False
    roe = mean([div(x, e) if e and e > 0 else None for x, e in zip(ni, a["eq"][-5:])])
    de, tle = div(q.get("debt"), q.get("eq")), div(q.get("tl"), q.get("eq"))
    if de is None and tle is not None and 0 <= tle <= cfg["debt_to_equity_max"]:
        de_ok, de_v = True, f"總負債才 {pct(tle, 0)}"
    else:
        de_ok, de_v = (None if de is None else 0 <= de <= cfg["debt_to_equity_max"]), pct(de, 0)
    avg = mean(ni) if None not in ni else None
    pe5 = div(c["mcap"], avg) if avg and avg > 0 else None
    w = (c["px"] or {}).get("c") or []
    hi = max(w) if len(w) >= 200 else None
    dd = c["price"] / hi - 1 if hi else None
    mdd = c["mkt_dd"]
    own, mkt = dd is not None and dd <= -cfg["stock_drawdown"], mdd is not None and mdd <= -cfg["market_drawdown"]
    panic = True if own or mkt else None if dd is None or mdd is None else False
    tgt = None
    if pe5 and (hi or mkt):
        tgt = c["price"] / pe5 * cfg["price_to_avg_eps_max"]
        if not mkt:                       # 大盤沒有恐慌時，個股自己要先跌四成才算悲觀
            tgt = min(tgt, hi * (1 - cfg["stock_drawdown"]))
    fl = ["近四季虧損：先分清楚是暫時還是結構性"] if (c["ttm"].get("ni") or 0) < 0 else []
    if c["peers"] < 5:
        fl.append(f"同業只有 {c['peers']} 家，「產業領導者」這一項參考性低")
    if short:
        fl.append("資料只有 4 年，用 4 年平均代替 5 年平均")
    return {"flags": fl, "level": "個股極度悲觀" if own else "大盤恐慌" if mkt else "願望清單", "target": tgt, "sort": pe5 or 99,
            "show": {"股價／五年平均盈餘": pe5, "離五年高點": dd, "五年平均ROE": roe, "同業營收排名": f"{c['rank']}／{c['peers']}"},
            "checks": [
                check("產業領導者", c["rank"] <= cfg["sector_rank_max"] and c["rank"] <= max(1, c["peers"] / 2), f"營收第 {c['rank']} 名（共 {c['peers']} 家）", "前 5 名，且在同業前半"),
                check("營業利益為正", op_ok, f"五年中 {pos} 年" + (f"、{miss} 年缺資料" if miss else ""), "≥ 4 年"),
                check("五年平均 ROE", None if roe is None else roe >= cfg["roe_avg_min"], pct(roe), "≥ 10%"),
                check("有息負債／權益", de_ok, de_v, "≤ 60%"),
                check("股價／五年平均盈餘", None if avg is None else pe5 is not None and pe5 <= cfg["price_to_avg_eps_max"], fx(pe5, 1), "≤ 12 倍", "price"),
                check("極度悲觀", panic, f"離五年高點 {pct(dd, 0)}；大盤離一年高點 {pct(mdd, 0)}", "個股 ≤ −40% 或大盤 ≤ −20%", "price")]}
