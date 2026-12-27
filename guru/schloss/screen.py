# -*- coding: utf-8 -*-
"""許洛斯篩網：便宜買資產。心法見專案文件「大師心法_2_許洛斯」。
只用許洛斯的規則：淨值、低負債、多年低點、歷史夠長。不看成長、不看毛利率、不要求多頭。"""
from guru.data.metrics import div, fx, pct
from guru.engine import check

ID, NAME = "SCHLOSS", "許洛斯"
NOTE = "靠分散保護自己：目標 50–100 檔，少於 30 檔不算這套策略。首筆只買預算的三分之一，每跌 10% 再加一批。"
ASK = ["為什麼跌到新低？是暫時的，還是淨值會繼續流失？", "淨值裡有沒有賣不掉的存貨或過時設備？", "誰控制這家公司？名聲如何？", "再跌 20%，我還有錢、也願意加碼嗎？"]


def evaluate(c, cfg):
    a, q = c["a"], c["q"]
    eq = q.get("eq")
    if eq is None:
        return None
    tang = eq - (q.get("gw") or 0) - (q.get("itg") or 0)      # 扣掉商譽與無形資產
    pb, pb_raw = (div(c["mcap"], tang) if tang > 0 else None), (div(c["mcap"], eq) if eq > 0 else None)
    lev = div(q.get("tl"), q.get("te") or eq) if (q.get("te") or eq) > 0 else None
    w = ((c["px"] or {}).get("c") or [])[-cfg["low_weeks"]:]
    low = min(w) if len(w) >= 100 else None
    near = div(c["price"], low)
    prof = [x for x in a["ni"] if x is not None]
    good = sum(1 for x in prof if x > 0)
    good_ok = good >= cfg["profit_years"]
    if c.get("short") and not good_ok and len(prof) - good <= 10 - cfg["profit_years"]:
        good_ok = None                                       # 只有幾年資料，還不能斷定
    e = [x for x in a["eq"] if x is not None] + [eq]
    k = cfg["bvps_decline_years"]
    fall = len(e) > k and all(e[-i] < e[-i - 1] for i in range(1, k + 1))
    ly = c["listed_years"]
    tgt = None
    if low and tang > 0:
        tgt = min(low * cfg["near_low_ratio"], tang * cfg["pb_max"] / c["mcap"] * c["price"])
    fl = [] if c["enriched"] else ["台股淨值尚未扣除無形資產，請人工確認"]
    if (c["ttm"].get("ni") or 0) < 0:
        fl.append("近四季虧損")
    return {"level": "三分之二淨值以下" if pb and pb <= cfg["pb_bonus"] else "淨值以下", "target": tgt, "sort": pb or 9, "flags": fl,
            "show": {"股價／有形淨值": pb, "總負債／權益": lev, "距三年低點": None if near is None else near - 1, "殖利率": c["dy"]},
            "checks": [
                check("總負債／股東權益", None if q.get("tl") is None else lev is not None and lev < cfg["liabilities_to_equity_max"], pct(lev, 0), "< 100%"),
                check("歷史夠長", None if ly is None else ly >= cfg["listed_years_min"], f"{fx(ly, 0)} 年", "≥ 10 年"),
                check("多數年份賺錢", good_ok, f"{len(prof)} 年中 {good} 年", "十年中 ≥ 7 年"),
                check("淨值沒有連續流失", not fall, "連三年下降" if fall else "沒有連三年下降", "不可連降 3 年"),
                check("股價／有形淨值", pb is not None and pb <= cfg["pb_max"], fx(pb), "≤ 1.0（≥ 2.0 絕不買）", "price"),
                check("接近三年低點", None if near is None else near <= cfg["near_low_ratio"], "資料不足" if near is None else f"高於低點 {pct(near - 1, 0)}", "≤ 15%", "price"),
                check("加分：淨值三分之二以下", pb is not None and pb <= cfg["pb_bonus"], fx(pb), "≤ 0.67", "bonus"),
                check("加分：有配息", (c["dy"] or 0) > 0, pct(c["dy"]), "有", "bonus")]}
