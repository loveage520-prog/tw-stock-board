#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
穩健趨勢篩選＋短線異動 trend_screen.py（盤後 daily 執行，接在 kline.py 之後）
=============================================================================
完全使用當天已經抓好的資料，不另外連網：
    kline_out/k/*.json               上市櫃一年日 K（kline.py）
    pulse_data/flow/twse_T86_*、tpex_insti_dailyTrade_*   三大法人買賣超（sector_flow.py）
    pulse_data/extra/mops_*、latest.json                 月營收、注意／處置股（extra_board.py）
    pulse_data/pe/web.json、board/live.json              本益比、產業別
輸出：
    pulse_data/trend/latest.json     網頁用（build_site.py 複製成 ws/trend.json）
    pulse_data/trend/log.json        每天的名單，用來追蹤「上榜之後」的真實表現

穩健趨勢的條件（門檻改 RULE 就好）：
    股票池 20 日均成交額 ≥10 億 → 20 日漲跌停 ≤1 次 → 日波動 ≤ 股票池中位數 → 排除注意／處置 → 站上 MA10
    計分（滿分 5）：投信 10 日買超佔量 ≥3% 得 2、1～3% 得 1；外資＋投信 ≥10% 得 2、3～10% 得 1；MA20 上彎得 1
    3 分以上列入候選
計分依據是 trend_backtest.json 的一年回測：20 日強勢、爆量、營收年增在回測裡沒有加分效果，所以只顯示不計分。

用法：python trend_screen.py [--date 2026-12-24]
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
PD = BASE / "pulse_data"
KDIR = BASE / "kline_out" / "k"
OUT = PD / "trend"
log = logging.getLogger("trend")

RULE = {"min_value": 10.0, "max_limit": 1, "trust_hi": 3.0, "trust_lo": 1.0, "inst_hi": 10.0, "inst_lo": 3.0,
        "score_min": 3, "near": 0.03, "far": 0.08, "stop_atr": 0.5, "etf_like": 25.0,
        "s_value": 0.5, "s_vol": 2.5, "s_chg": 0.04, "s_gap": 0.025}
LOG_DAYS = 150


def js(p: Path, default=None):
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def num(s) -> float:
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return np.nan


def r_(v, n=2):
    return None if v is None or not np.isfinite(v) else round(float(v), n)


def load_prices():
    ref = js(KDIR / "2330.json")
    if not ref:
        raise SystemExit("找不到日 K（kline_out/k），先執行 kline.py")
    ix = pd.to_datetime(ref["d"])[-245:]  # 日 K 檔改存兩年後，篩選與回測仍只用最近一年，結果才和以前一致
    p, names, mk = {k: {} for k in "ohlcv"}, {}, {}
    for f in KDIR.glob("*.json"):
        if not re.fullmatch(r"[1-9]\d{3}", f.stem):
            continue
        j = js(f)
        if not j or len(j["d"]) < 21:
            continue
        d = pd.to_datetime(j["d"])
        for k, s in zip("ohlcv", ("o", "h", "l", "c_", "v")):
            p[k][f.stem] = pd.Series(j[s], index=d, dtype=float)
        names[f.stem], mk[f.stem] = j["n"], j["m"]
    return {k: pd.DataFrame(v).reindex(ix) for k, v in p.items()}, names, mk


def load_inst(ix, codes, mk):
    """外資、投信買賣超（張）；沒有檔案的日子維持 NaN，不當成 0"""
    fo = pd.DataFrame(np.nan, index=ix, columns=codes)
    tr = fo.copy()
    for market, pat in (("上市", "twse_T86_{}.json"), ("上櫃", "tpex_insti_dailyTrade_{}.json")):
        cols = [c for c in codes if mk[c] == market]
        for d in ix:
            j = js(PD / "flow" / pat.format(f"{d:%Y%m%d}"))
            if not j:
                continue
            if market == "上市":
                fl, rows = j.get("fields") or [], j.get("data") or []
                a = next((i for i, x in enumerate(fl) if "外陸資買賣超股數" in x), None)
                b = next((i for i, x in enumerate(fl) if x.startswith("投信買賣超")), None)
            else:  # 櫃買欄位名稱重複，用位置：4＝外資（不含自營），13＝投信
                rows, a, b = (j.get("tables") or [{}])[0].get("data") or [], 4, 13
            if not rows or a is None or b is None:
                continue
            m = {str(x[0]).strip(): (num(x[a]) / 1000, num(x[b]) / 1000) for x in rows}
            fo.loc[d, cols] = [m.get(c, (0.0, 0.0))[0] for c in cols]
            tr.loc[d, cols] = [m.get(c, (0.0, 0.0))[1] for c in cols]
    return fo, tr


def factors(p, fo, tr):
    o, h, l_, c, v = (p[k] for k in "ohlcv")
    pc = c.shift(1)
    x = {"r": c / pc - 1, "gap": o / pc - 1, "val": c * v * 1000 / 1e8}
    x["av"] = x["val"].rolling(20).mean()
    rng = np.maximum(h - l_, np.maximum((h - pc).abs(), (l_ - pc).abs()))
    x["atr"] = rng.rolling(15).mean()
    x["ap"] = x["atr"] / c * 100
    x["lim"] = (x["r"].abs() >= 0.095).rolling(20).sum()
    for n in (10, 20, 60):
        x[f"ma{n}"] = c.rolling(n).mean()
    x["ret20"], x["ret60"] = c / c.shift(20) - 1, c / c.shift(60) - 1
    v10 = v.rolling(10).sum()
    x["tr10"], x["fr10"] = tr.rolling(10).sum() / v10 * 100, fo.rolling(10).sum() / v10 * 100
    x["in10"] = x["tr10"] + x["fr10"]
    x["pos"] = ((fo + tr) > 0).where(fo.notna()).rolling(10).sum()
    x["volr"] = v / v.shift(1).rolling(20).mean()
    x["liq"] = x["av"] >= RULE["min_value"]
    return x


def score_of(tr10, in10, up) -> int:
    s = 2 if tr10 >= RULE["trust_hi"] else 1 if tr10 >= RULE["trust_lo"] else 0
    s += 2 if in10 >= RULE["inst_hi"] else 1 if in10 >= RULE["inst_lo"] else 0
    return s + (1 if up else 0)


def revenue():
    """最新月營收：{代號: [月份, 年增%, 累計年增%]}"""
    out = {}
    for kind in ("sii", "otc"):
        for f in sorted((PD / "extra").glob(f"mops_{kind}_2*.json"))[-2:]:
            ym = f.stem[-6:]
            for c, v in (js(f) or {}).items():
                if len(v) >= 7:
                    out[c] = [f"{ym[:4]}/{ym[4:]}", v[5], v[6]]
    return out


def industries() -> dict:
    """產業別：同一檔有多個分類時，取比「電子工業」更細的那個"""
    out = {}
    fs = sorted((PD / "flow").glob("stock_info_*.json"))
    j = js(fs[-1]) if fs else None
    if j:
        for k, c in j["stock_id"].items():
            v = j["industry_category"][k]
            if c not in out or out[c] in ("電子工業", "化學生技醫療", "其他"):
                out[c] = v
    return out


def market(p, x, i):
    c = p["c"]
    r = x["r"].iloc[i]
    gu = x["gap"].iloc[i] >= RULE["s_gap"]
    fail = gu & (c.iloc[i] < p["o"].iloc[i])
    out = {"up": int((r > 0).sum()), "dn": int((r < 0).sum()), "flat": int((r == 0).sum()), "gu": int(gu.sum()), "guf": int(fail.sum())}
    t = js(KDIR / "TAIEX.json")
    if t:
        s = pd.Series(t["c_"], index=pd.to_datetime(t["d"])).loc[:c.index[i]]
        if len(s) >= 60:
            out.update(ix=r_(s.iloc[-1]), ch=r_(s.iloc[-1] / s.iloc[-2] - 1, 5), ma20=r_(s.iloc[-20:].mean()), ma60=r_(s.iloc[-60:].mean()), ixd=f"{s.index[-1]:%Y-%m-%d}")
    return out


def screen(p, x, i, names, mk, ind, pe, rev, bad):
    c, now = p["c"], {k: v.iloc[i] for k, v in x.items()}
    px, lo = c.iloc[i], p["l"].iloc[i]
    liq = now["liq"] & px.notna()
    med, b20, b60 = now["ap"][liq].median(), now["ret20"][liq].median(), now["ret60"][liq].median()
    f1 = liq & (now["lim"] <= RULE["max_limit"])
    f2 = f1 & (now["ap"] <= med)
    f3 = f2 & ~pd.Series({k: k in bad for k in c.columns})
    f4 = f3 & (px >= now["ma10"])
    up = x["ma20"].iloc[i] > x["ma20"].iloc[i - 5]
    rows = []
    for k in c.columns[f4]:
        sc = score_of(now["tr10"][k], now["in10"][k], up[k])
        if sc < RULE["score_min"]:
            continue
        ma20 = now["ma20"][k]
        d20 = px[k] / ma20 - 1
        stop = (ma20 if d20 >= 0 else now["ma10"][k]) - RULE["stop_atr"] * now["atr"][k]
        e = pe.get(k) or []
        rows.append({"c": k, "n": names[k], "m": mk[k], "i": ind.get(k, ""), "p": r_(px[k]), "ch": r_(now["r"][k], 5), "s": sc,
                     "av": r_(now["av"][k], 1), "ap": r_(now["ap"][k], 1), "lim": int(now["lim"][k]), "d20": r_(d20, 4), "d10": r_(px[k] / now["ma10"][k] - 1, 4),
                     "d60": r_(px[k] / now["ma60"][k] - 1, 4), "up": bool(up[k]), "rs20": r_(now["ret20"][k] - b20, 4), "rs60": r_(now["ret60"][k] - b60, 4),
                     "tr": r_(now["tr10"][k], 1), "fr": r_(now["fr10"][k], 1), "in": r_(now["in10"][k], 1),
                     "pos": int(now["pos"][k]) if np.isfinite(now["pos"][k]) else None, "stop": r_(stop) if stop < px[k] else None,
                     "z": "near" if 0 <= d20 <= RULE["near"] or 0 <= px[k] / now["ma10"][k] - 1 <= RULE["near"] and d20 <= RULE["far"] else "far" if d20 > RULE["far"] else "mid",
                     "etf": bool(now["tr10"][k] >= RULE["etf_like"]), "rev": rev.get(k), "pe": e[0] if e else None, "dy": e[2] if len(e) > 2 else None})
    order = {"near": 0, "mid": 1, "far": 2}
    rows.sort(key=lambda r: (-r["s"], order[r["z"]], r["ap"]))
    fun = [["均成交額 ≥10 億", int(liq.sum())], ["20 日漲跌停 ≤1 次", int(f1.sum())], ["日波動不高於中位數", int(f2.sum())],
           ["排除注意／處置", int(f3.sum())], ["站上 MA10", int(f4.sum())], [f"{RULE['score_min']} 分以上", len(rows)]]
    pool = {"med": r_(med, 1), "b20": r_(b20, 4), "b60": r_(b60, 4), "all": int(px.notna().sum())}
    # 短線異動：爆量、大漲跌、跳空。回測顯示追進去平均輸給股票池，所以當警示看
    act = px.notna() & (now["val"] >= RULE["s_value"]) & now["r"].notna()
    lng, wrn = [], []
    for k in c.columns[act]:
        r, vr, g = now["r"][k], now["volr"][k], now["gap"][k]
        hold = px[k] >= p["o"].iloc[i][k]
        L, W = [], []
        if vr >= RULE["s_vol"]:
            (L if r >= 0 else W).append(f"爆量 {vr:.1f} 倍")
        if r >= RULE["s_chg"] and vr >= 1.5:
            L.append("漲停" if r >= 0.095 else "大漲")
        elif r <= -RULE["s_chg"]:
            W.append("跌停" if r <= -0.095 else "大跌")
        if g >= RULE["s_gap"]:
            if hold and r > 0:
                L.append(f"跳空 {g * 100:+.1f}% 守住")
            elif not hold:
                W.append(f"開高走低（開 {g * 100:+.1f}%）")
        elif g <= -RULE["s_gap"]:
            W.append(f"跳空下跌 {g * 100:.1f}%")
        row = {"c": k, "n": names[k], "m": mk[k], "i": ind.get(k, ""), "p": r_(px[k]), "ch": r_(r, 5), "v": r_(now["val"][k], 1), "vr": r_(vr, 1),
               "lim": int(now["lim"][k]) if np.isfinite(now["lim"][k]) else None, "bad": bad.get(k)}
        if W:
            wrn.append({**row, "t": W + L})
        elif L:
            lng.append({**row, "t": L})
    key = lambda r: (-len(r["t"]), -r["v"])  # noqa: E731
    return rows, fun, pool, sorted(lng, key=key), sorted(wrn, key=key)


def track(lg, p, x):
    """上榜之後的真實表現：隔天開盤買，和同一天的股票池平均比；只用已經過完的天數"""
    o, c, ix = p["o"], p["c"], p["c"].index
    out = {}
    for h in (5, 10, 20):
        ex, ret, n = [], [], 0
        for d, rows in lg.items():
            t = ix.get_indexer([pd.Timestamp(d)])[0]
            if t < 0 or t + h >= len(ix):
                continue
            fw = c.iloc[t + h] / o.iloc[t + 1] - 1
            pool = fw[x["liq"].iloc[t]].mean()
            g = fw.reindex([r[0] for r in rows]).dropna()
            if len(g):
                ex.append(g.mean() - pool)
                ret.append(g.mean())
                n += len(g)
        if ex:
            out[str(h)] = {"days": len(ex), "n": n, "ret": r_(np.mean(ret), 4), "ex": r_(np.mean(ex), 4)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD，預設最新一天")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    p, names, mk = load_prices()
    if a.date:
        p = {k: v.loc[:a.date] for k, v in p.items()}
    ix, codes = p["c"].index, list(p["c"].columns)
    fo, tr = load_inst(ix[-30:], codes, mk)
    fo, tr = fo.reindex(ix), tr.reindex(ix)
    x = factors(p, fo, tr)
    i = len(ix) - 1
    day = f"{ix[i]:%Y-%m-%d}"
    tw = [c for c in codes if mk[c] == "上市"]
    otc = [c for c in codes if mk[c] == "上櫃"]
    miss = [f"{m} {d:%m/%d}" for m, cs in (("上市", tw), ("上櫃", otc)) for d in ix[-10:] if fo.loc[d, cs].isna().all()]
    if miss:  # 法人資料不齊就不出名單：寧可留昨天的，也不要用缺一半的資料算出錯的分數
        log.warning("最近 10 日法人資料有缺：%s，這次不更新", "、".join(miss))
        sys.exit(1)
    extra = js(PD / "extra" / "latest.json", {}) or {}
    w = extra.get("warn") or {}
    bad = {r["c"]: "注意" for r in w.get("notice", [])}
    bad.update({r["c"]: "處置" for r in w.get("punish", [])})
    live = js(PD / "board" / "live.json", {}) or {}
    ind = {**{r[0]: r[3] for r in live.get("r", []) if r[3]}, **industries()}
    pj = js(PD / "pe" / "web.json", {}) or {}
    rev = revenue()
    rows, fun, pool, lng, wrn = screen(p, x, i, names, mk, ind, pj.get("s") or {}, rev, bad)
    OUT.mkdir(parents=True, exist_ok=True)
    lg = (js(OUT / "log.json", {}) or {}) if not a.date else {}
    lg[day] = [[r["c"], r["s"], r["p"], r["stop"]] for r in rows]
    lg = dict(sorted(lg.items())[-LOG_DAYS:])
    prev = [d for d in lg if d < day]
    old = {r[0] for r in lg[prev[-1]]} if prev else None
    for r in rows:
        r["new"] = old is not None and r["c"] not in old
    out = {"t": f"{datetime.now():%Y-%m-%d %H:%M}", "d": day, "mkt": market(p, x, i), "pool": pool, "fun": fun, "rows": rows,
           "out": [[c, names.get(c, c)] for c in sorted(old - {r["c"] for r in rows})] if old else [],
           "short": {"nl": len(lng), "nw": len(wrn), "l": lng[:40], "w": wrn[:40]}, "track": {"since": min(lg), "h": track(lg, p, x)},
           "src": {"px": pool["all"], "tw": len(tw), "otc": len(otc), "rev": sum(1 for c in codes if c in rev), "revm": max((v[0] for v in rev.values()), default=None),
                   "warn": w.get("date"), "np": len(w.get("punish", [])), "nn": len(w.get("notice", [])), "pe": pj.get("date")},
           "bt": js(BASE / "trend_backtest.json")}
    (OUT / "latest.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    if not a.date:
        (OUT / "log.json").write_text(json.dumps(lg, ensure_ascii=False, separators=(",", ":")), "utf-8")
    log.info("%s 穩健候選 %d 檔、短線偏多 %d、警示 %d（掃描 %d 檔）", day, len(rows), len(lng), len(wrn), pool["all"])


if __name__ == "__main__":
    main()
