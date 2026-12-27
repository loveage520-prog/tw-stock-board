# -*- coding: utf-8 -*-
"""巴菲特篩網：好公司＋合理價。心法見專案文件「大師心法_1_巴菲特」。
只用巴菲特的規則：ROE、業主盈餘、一美元測試、內在價值折價。不看均線、不看創新低、不看 PEG。"""
from guru.data.metrics import cagr, div, fx, last, mean, pct
from guru.engine import check

ID, NAME = "BUFFETT", "巴菲特"
NOTE = "買好公司，價格低於內在價值才出手；沒有合格標的就持有現金。金融業不適用。"
ASK = ["我能說清楚這家公司十年後怎麼賺錢嗎？", "ROE 高是靠本事，還是靠負債或一次性獲利？", "經營者誠實、會為股東分配資本嗎？", "明天起休市五年，我還願意買嗎？"]


def owner_earnings(ni, da, capex5):
    """淨利＋折舊攤銷－維持性資本支出。維持性支出沒有揭露，用「折舊攤銷」和「近五年平均資本支出」取大者（保守）"""
    return None if ni is None or da is None or capex5 is None else ni + da - max(da, capex5)


def intrinsic(oe, g, cfg):
    r, t = cfg["discount"], cfg["terminal"]
    v = sum(oe * (1 + g) ** i / (1 + r) ** i for i in range(1, 11))
    return v + oe * (1 + g) ** 10 * (1 + t) / (r - t) / (1 + r) ** 10


def evaluate(c, cfg):
    if c["fin"]:
        return None
    a, n = c["a"], len(c["y"])
    roe = [div(x, e) if e and e > 0 else None for x, e in zip(a["ni"], a["eq"])]
    full = n >= cfg["min_years"] and None not in roe
    avg, low = mean(roe), min((x for x in roe if x is not None), default=None)
    strict = full and avg >= cfg["roe_avg_strict"] and low >= cfg["roe_min_strict"]
    watch = full and avg >= cfg["roe_avg_watch"] and low >= cfg["roe_min_watch"]
    roe_ok = watch if n >= cfg["min_years"] and None not in roe else (None if n >= cfg["min_years"] and all(e is None or e <= 0 or r is not None for r, e in zip(roe, a["eq"])) and None in a["eq"] else False)
    short = c.get("short") and n < cfg["min_years"]          # 資料來源只有幾年：看得到的年度都合格才列「缺資料」
    if short:
        roe_ok = None if None not in roe and avg >= cfg["roe_avg_watch"] and low >= cfg["roe_min_watch"] else False
        strict = roe_ok is None and avg >= cfg["roe_avg_strict"] and low >= cfg["roe_min_strict"]
    loss = sum(1 for x in a["ni"] if x is not None and x < 0)
    # 有息負債：查不到時，若「總負債」都已低於門檻，也可以確定符合
    q = c["q"]
    de, tle = div(q.get("debt"), q.get("eq")), div(q.get("tl"), q.get("eq"))
    if de is None and tle is not None and 0 <= tle <= cfg["debt_to_equity_max"]:
        de_ok, de_v = True, f"總負債才 {pct(tle, 0)}"
    else:
        de_ok, de_v = (None if de is None else 0 <= de <= cfg["debt_to_equity_max"]), pct(de, 0)
    oe = [owner_earnings(a["ni"][i], a["da"][i], mean(a["capex"][max(0, i - 4):i + 1])) for i in range(n)]
    known = [x for x in oe if x is not None]
    pos = sum(1 for x in known if x > 0)
    need = cfg["owner_earnings_positive_years"]
    pos_ok = True if pos >= need else (None if pos + (n - len(known)) + (cfg["min_years"] - n if short else 0) >= need else False)
    # 一美元測試：五年市值增加 ÷ 五年保留下來的淨值增加（近似：用目前股數回推五年前市值）
    # 市值用「頭一年平均」對「最近一年平均」：他要看的是長期創造的價值，不能因為這週股價跌到合理價就變成不合格
    px, dollar, dol_ok = (c["px"] or {}).get("c") or [], None, None
    if len(px) > 200 and len(a["eq"]) >= 6 and a["eq"][-1] is not None and a["eq"][-6] is not None:
        gain, kept = (mean(px[-52:]) - mean(px[:52])) * c["mcap"] / c["price"], a["eq"][-1] - a["eq"][-6]
        dollar = gain / kept if kept > 0 else None
        dol_ok = dollar >= cfg["retained_dollar_min"] if kept > 0 else gain > 0
    base = None
    if known and oe[-1] is not None:
        base = min(oe[-1], mean(last(known, 3)))
        if c["ttm"].get("ni") is not None:                  # 近四季已經衰退的，用較低的數字估，避免拿去年的好成績定價
            base = min(base, oe[-1] + c["ttm"]["ni"] - a["ni"][-1])
    g = cagr(a["ni"][-6], a["ni"][-1], 5) if n >= 6 else None
    g = min(max(g or 0, 0), cfg["growth_cap"])
    val = intrinsic(base, g, cfg) if base and base > 0 else None
    p2v = div(c["mcap"], val)
    y = div(base, c["mcap"])
    tgt = c["price"] / p2v * cfg["price_to_value_max"] if p2v else None
    if tgt and base:
        tgt = min(tgt, base / cfg["oe_yield_min"] / c["mcap"] * c["price"])
    fl = []
    if c["ttm"].get("ni") is not None and a["ni"][-1] and c["ttm"]["ni"] < 0.8 * a["ni"][-1]:
        fl.append(f"近四季獲利比上一年度少 {pct(1 - c['ttm']['ni'] / a['ni'][-1], 0)}，先弄清楚原因")
    if dol_ok and dollar is not None and dollar < 1.2:
        fl.append(f"一美元測試只有 {fx(dollar)}，剛好過關；股價若長期待在低檔，這一項會變成不合格")
    return {"flags": fl, "level": "嚴格" if strict else "觀察", "target": tgt, "sort": (0 if strict else 10) + (p2v or 9),
            "show": {"十年平均ROE": avg, "最差一年ROE": low, "業主盈餘殖利率": y, "股價／估值": p2v},
            "checks": [
                check("十年 ROE", roe_ok, f"平均 {pct(avg)}、最低 {pct(low)}（{n} 年）", "平均 ≥ 15%、每年 ≥ 10%；嚴格級 20%／15%"),
                check("沒有虧損年", loss <= cfg["loss_years_max"], f"{loss} 年虧損", "0 年"),
                check("有息負債／權益", de_ok, de_v, "≤ 50%"),
                check("業主盈餘為正", pos_ok, f"{pos} 年為正、{n - len(known)} 年缺資料", "10 年中 ≥ 8 年"),
                check("一美元測試", dol_ok, "淨值未增加，改看市值是否上升" if dollar is None and dol_ok is not None else fx(dollar), "五年市值增加（年平均價）÷ 淨值增加 ≥ 1"),
                check("業主盈餘殖利率", None if y is None and pos_ok is None else (y or 0) >= cfg["oe_yield_min"], pct(y), "≥ 5%", "price"),
                check("股價／內在價值", None if p2v is None and pos_ok is None else bool(p2v) and p2v <= cfg["price_to_value_max"], pct(p2v, 0), "≤ 75%", "price")]}
