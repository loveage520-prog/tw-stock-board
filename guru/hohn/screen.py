# -*- coding: utf-8 -*-
"""霍恩篩網：壁壘、定價權、長期持有。心法見專案文件「大師心法_5_霍恩」。
財報只能看到壁壘的「結果」，所以財報全過也只會是「待你判斷」，要在 moat.yaml 寫下至少兩種壁壘才算通過。"""
from pathlib import Path

import yaml

from guru.data.metrics import cagr, div, fx, pct, std
from guru.engine import check

ID, NAME = "HOHN", "霍恩"
NOTE = "便宜但壁壘不足，第一關就淘汰。個人版單一持股建議不超過 10–15%。"
ASK = ["有錢的新對手，五年內能複製它嗎？", "客戶不用它，會有多麻煩？", "它能漲價而不掉客戶嗎？過去有證據嗎？", "什麼技術可能讓它變成下一個黃頁？", "經營者會不會把現金拿去做爛併購？"]
TYPES = ("實體資產", "智慧財產", "已安裝基礎", "網路效應", "轉換成本", "品牌")


def load_moat(f) -> dict:
    """讀人工壁壘。代號不加引號也可以；類型寫錯、沒寫證據的不算，並印出提醒"""
    try:
        d = yaml.load(Path(f).read_text("utf-8-sig"), Loader=yaml.BaseLoader) or {}
    except yaml.YAMLError as e:
        print(f"⚠ moat.yaml 格式有誤，這次全部當成還沒填：{str(e).splitlines()[-1].strip()}")
        return {}
    out = {}
    for code, v in (d.items() if isinstance(d, dict) else ()):
        good = {k: t for k, t in v.items() if k in TYPES and str(t).strip()} if isinstance(v, dict) else {}
        for k in (v if isinstance(v, dict) else {}):
            if k not in good:
                print(f"⚠ moat.yaml {code}「{k}」不算：" + ("沒有寫證據" if k in TYPES else "不是六種壁壘之一"))
        out[str(code).strip().upper()] = good
    return out


MOAT = load_moat(Path(__file__).parent / "moat.yaml")
# 他避開的產業：銀行、保險、資產管理、汽車、零售、原物料、化石燃料、航空、媒體、廣告代理
BAD_TW = {"金融保險業", "金融業", "汽車工業", "貿易百貨業", "貿易百貨", "水泥工業", "塑膠工業", "鋼鐵工業", "橡膠工業", "造紙工業", "化學工業", "油電燃氣業", "農業科技業", "食品工業", "紡織纖維", "玻璃陶瓷", "文化創意業"}
BAD_US2 = ("10", "12", "13", "14", "26", "29", "33", "52", "53", "54", "55", "56", "57", "58", "59", "60", "61", "62", "63", "64", "67")
BAD_US4 = ("3711", "3713", "3714", "4512", "4513", "4522", "4832", "4833", "4841", "2711", "2721", "7311", "7310", "7812", "2810", "2820", "2821", "2860", "2870", "5010", "5500")
OK_US = ("6794",)
TECH_TW = {"半導體業", "電腦及週邊設備業", "光電業", "通信網路業", "電子零組件業", "電子通路業", "資訊服務業", "其他電子業", "數位雲端"}


def evaluate(c, cfg):
    tw = c["market"] == "TW"
    bad = c["fin"] or (c["sector"] in BAD_TW if tw else (c["sic"][:2] in BAD_US2 or c["sic"] in BAD_US4) and c["sic"] not in OK_US)
    if bad:
        return None
    n, a = cfg["years"], c["a"]
    short = c.get("short") and len(c["y"]) < n
    if len(c["y"]) < n and not short:
        return None
    ni, eq = a["ni"][-n:], a["eq"][-n:]
    roe = [div(x, e) if e and e > 0 else None for x, e in zip(ni, eq)]
    neg = any(e is not None and e <= 0 for e in eq)
    low = min((x for x in roe if x is not None), default=None)
    # 大量買回庫藏股會讓淨值變負，ROE 沒有意義：只要年年賺錢就先列「資料不足」交給人看
    roe_ok = False if low is not None and low < cfg["roe_min_each_year"] else (None if None in roe and all(x is None or x > 0 for x in ni) else None not in roe)
    gm = [div(g, r) for g, r in zip(a["gp"][-n:], a["rev"][-n:])]
    sd = std(gm) if sum(x is not None for x in gm) >= n - 2 else None
    sd_ok = None if sd is None else sd <= cfg["gross_margin_std_max"]
    if short:                                                # 只有幾年資料：看得到的都合格也只能列「缺資料」
        roe_ok = None if roe_ok else roe_ok
        sd = std(gm) if None not in gm else None
        sd_ok = False if sd is not None and sd > cfg["gross_margin_std_max"] else None
    om = div(c["ttm"].get("op"), c["ttm"].get("rev"))
    if om is None:
        om = div(a["op"][-1], a["rev"][-1])
    cfo, cap, n5 = a["cfo"][-5:], a["capex"][-5:], a["ni"][-5:]
    s_ni = sum(n5) if None not in n5 else None
    s_cfo = sum(cfo) if None not in cfo else None
    fcf5 = s_cfo - sum(cap) if s_cfo is not None and None not in cap else None
    conv = div(fcf5, s_ni) if s_ni and s_ni > 0 else None
    if conv is not None:
        conv_ok, conv_v = conv >= cfg["fcf_conversion_min"], pct(conv, 0)
    elif s_cfo is not None and s_ni and s_cfo / s_ni < cfg["fcf_conversion_min"]:   # 連營業現金流都不夠，扣掉資本支出更不可能
        conv_ok, conv_v = False, f"營業現金流才 {pct(s_cfo / s_ni, 0)}"
    else:
        conv_ok, conv_v = None, "缺資本支出"
    g = cagr(a["rev"][-6], a["rev"][-1], 5) if len(a["rev"]) >= 6 else None
    if short and len(a["rev"]) >= 4:
        g = cagr(a["rev"][-4], a["rev"][-1], 3)
    fcf = cfo[-1] - cap[-1] if cfo[-1] is not None and cap[-1] is not None else None
    if fcf is not None and c["ttm"].get("ni") is not None and a["ni"][-1] is not None:
        fcf = min(fcf, fcf + c["ttm"]["ni"] - a["ni"][-1])     # 近四季已衰退就用較低的數字
    y = div(fcf, c["mcap"])
    tgt = fcf / cfg["fcf_yield_min"] / c["mcap"] * c["price"] if fcf and fcf > 0 else None
    m = MOAT.get(c["code"]) or {}
    fl = ["淨值曾為負（多半是買回庫藏股），ROE 無法計算"] if neg else []
    if c["sector"] in TECH_TW or (not tw and c["sic"] in ("7370", "7371", "7372", "7373", "7374", "3674", "3570", "3571", "3576")):
        fl.append("科技業：他多半避開或限制比重")
    return {"level": "壁壘已確認" if len(m) >= cfg["moat_types_min"] else "壁壘待你判斷", "needs_manual": len(m) < cfg["moat_types_min"], "target": tgt, "sort": -(y or 0), "flags": fl,
            "show": {"八年最低ROE": low, "營業利益率": om, "現金轉換": conv, "自由現金流殖利率": y},
            "checks": [
                check("八年每年 ROE", roe_ok, f"最低 {pct(low)}", "≥ 15%"),
                check("毛利率穩定", sd_ok, "資料不足" if sd is None else f"標準差 {pct(sd)}", "≤ 3 個百分點"),
                check("營業利益率", None if om is None else om >= cfg["op_margin_min"], pct(om), "≥ 20%"),
                check("現金轉換", conv_ok, conv_v, "五年自由現金流／淨利 ≥ 80%"),
                check("三年營收成長" if short else "五年營收成長", None if g is None else g >= cfg["revenue_cagr_min"], pct(g) + "／年", "≥ 5%"),
                check("自由現金流殖利率", None if y is None else y >= cfg["fcf_yield_min"], pct(y), "≥ 3.5%", "price"),
                check("壁壘（人工）", None if not m else len(m) >= cfg["moat_types_min"], "、".join(m) or "尚未填寫", "至少兩種，附證據", "bonus")]}
