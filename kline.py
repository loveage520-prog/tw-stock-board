#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
個股／大盤日 K 資料 kline.py（盤後 daily 執行一次）
=====================================================
抓上市櫃普通股＋加權指數、櫃買指數近一年日 K，每檔存成一個小 JSON：
    kline_out/k/2330.json、kline_out/k/TAIEX.json、kline_out/k/OTC.json
內容：{"c":代號,"n":名稱,"d":[日期...],"o":[...],"h":[...],"l":[...],"c_":[收盤...],"v":[成交張數...]}
之後由 cloud/daily.py 推到 GitHub 的 kline 分支，網頁點個股時再讀取（只讀那一檔，不會拖慢網頁）。
另外附上 ETF：0050、0056、00878、00919、00981A、00980A、00985A。

用法：python kline.py
"""
from __future__ import annotations

import json
import logging
import math
import sys
import time
import warnings
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
OUT = BASE / "kline_out" / "k"
log = logging.getLogger("kline")
warnings.filterwarnings("ignore")
EXTRA = {"0050": ("元大台灣50", "上市"), "0056": ("元大高股息", "上市"), "00878": ("國泰永續高股息", "上市"),
         "00919": ("群益台灣精選高息", "上市"), "00981A": ("主動統一台股增長", "上市"), "00980A": ("主動野村臺灣優選", "上市"),
         "00985A": ("主動野村台灣50", "上市")}
SINCE = f"{datetime.now() - timedelta(days=830):%Y-%m-%d}"  # 台股抓兩年多：圖可看 2 年，開頭的 MA60 也算得出來
MKT: dict[str, str] = {}
INDEX = {"TAIEX": ("^TWII", "加權指數"), "OTC": ("^TWOII", "櫃買指數")}


def r(v, n=2):
    return None if v is None or v != v or math.isinf(v) else round(float(v), n)


_LAST: dict | None = None


def last_board() -> dict:
    """盤中工作收盤時存的全市場報價 {d: 日期, q: {代號: [價, 開, 高, 低, 量(張)]}}；收盤後的才用"""
    global _LAST
    if _LAST is None:
        _LAST = {"d": None, "q": {}}
        try:
            j = json.loads((BASE / "pulse_data" / "board" / "live.json").read_text("utf-8"))
            if j.get("mode") == "收盤" or j.get("t", "") >= "13:30":  # 凌晨重跑時 t 是 02:00，但內容是收盤價
                _LAST = {"d": j["d"], "q": {x[0]: [x[4], x[6], x[7], x[8], x[9]] for x in j["r"]}}
                from publish_prep import index_now
                for k, i in index_now().items():
                    if i[3] == j["d"] and len(i) >= 7:
                        _LAST["q"][k] = [i[0], i[4], i[5], i[6], 0]
        except (OSError, ValueError, KeyError, IndexError, ImportError):
            pass
    return _LAST


def patch_last(code: str, df):
    """Yahoo 的日線有時會晚一天才補上最新交易日：缺的話用收盤報價補一根"""
    b = last_board()
    x = b["q"].get(code)
    if not x or not x[0] or not len(df) or f"{df.index[-1]:%Y-%m-%d}" >= b["d"] or abs(x[0] / df["Close"].iloc[-1] - 1) > 0.25:
        return df
    import pandas as pd
    p, o, h, l_, v = x
    row = pd.DataFrame([{"Open": o or p, "High": h or p, "Low": l_ or p, "Close": p, "Volume": (v or 0) * 1000}],
                       index=[pd.Timestamp(b["d"], tz=df.index.tz)])
    return pd.concat([df, row])


def fill_index(code: str, df):
    """加權／櫃買中間缺的交易日（Yahoo 偶爾漏掉）：用每天的盤中紀錄 pulse_*.csv 補回"""
    import csv
    import pandas as pd
    col, have, rows = {"TAIEX": "taiex", "OTC": "otc"}[code], {f"{x:%Y-%m-%d}" for x in df.index}, {}
    for f in sorted((BASE / "pulse_data").glob("pulse_2*.csv")):
        n = f.stem.split("_")[1]
        d = f"{n[:4]}-{n[4:6]}-{n[6:8]}"
        if "_demo" in f.name or d in have or d < f"{df.index[0]:%Y-%m-%d}":
            continue
        try:
            rec = [r_ for r_ in csv.DictReader(open(f, encoding="utf-8-sig")) if r_.get(col)]
            if not rec or rec[-1]["time"] < "13:30":  # 沒記到收盤的不補，避免用盤中價當收盤
                continue
            v = [float(r_[col]) for r_ in rec]
        except (OSError, ValueError, KeyError):
            continue
        rows[pd.Timestamp(d, tz=df.index.tz)] = {"Open": v[0], "High": max(v), "Low": min(v), "Close": v[-1], "Volume": 0}
    return pd.concat([df, pd.DataFrame.from_dict(rows, orient="index")]).sort_index() if rows else df


def dump(code: str, name: str, df, vol_div: float, vu: str = "張", fname: str | None = None, m: str | None = None) -> bool:
    df = df.dropna(subset=["Close"])
    df = df[df["Close"] > 0]
    if len(df) < 5:
        return False
    if vu == "張" or code in INDEX:
        df = patch_last(code, df)
        if code in ("TAIEX", "OTC"):
            df = fill_index(code, df)
    nd = 0 if df["Close"].iloc[-1] >= 1000 and vu == "張" else 2
    o = {"c": code, "n": name, "m": m if m is not None else MKT.get(code, ""), "vu": vu, "t": f"{datetime.now():%Y-%m-%d %H:%M}",
         "d": [f"{x:%Y-%m-%d}" for x in df.index],
         "o": [r(x, nd) for x in df["Open"]], "h": [r(x, nd) for x in df["High"]],
         "l": [r(x, nd) for x in df["Low"]], "c_": [r(x, nd) for x in df["Close"]],
         "v": [int(x / vol_div) if x == x else 0 for x in df["Volume"]]}
    (OUT / f"{fname or code}.json").write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return True


US_INDEX = {"^GSPC": "S&P 500", "^IXIC": "那斯達克", "^DJI": "道瓊", "^SOX": "費城半導體", "^RUT": "羅素 2000", "^VIX": "VIX 恐慌指數"}


def us_file(sym: str) -> str:
    """美股檔名：us_NVDA、us__GSPC（^ 換成 _）"""
    return "us_" + sym.replace("^", "_").replace("/", "-")


def us_kline(yf) -> int:
    """美股：S&P 500＋額外清單＋產業／主題 ETF＋主要指數；成交量單位為萬股"""
    names = {}
    uf = sorted((BASE / "pulse_data" / "post").glob("us_universe_*.json"))
    if uf:
        names.update({x["s"]: x["n"] for x in json.loads(uf[-1].read_text("utf-8"))})
    try:
        from post_board import US_EXTRA
        for x in US_EXTRA:
            names.setdefault(x, x)
    except Exception:  # noqa: BLE001
        pass
    try:
        from us_flow import ETFS, BENCH
        names.setdefault(BENCH, "S&P 500 ETF")
        for e in ETFS:
            names.setdefault(e[0], e[1] + " ETF")
    except Exception:  # noqa: BLE001
        pass
    try:  # 產業鏈地圖上出現的美股
        for c in json.loads((BASE / "chain_data.json").read_text("utf-8"))["chains"]:
            for st in c["stages"]:
                for x in st["us"]:
                    names.setdefault(x[0], x[1])
    except Exception:  # noqa: BLE001
        pass
    try:
        from us_live import TWCHAIN
        for s_, n in TWCHAIN:
            names.setdefault(s_, n)
    except Exception:  # noqa: BLE001
        pass
    syms, ok = list(names), 0
    for i in range(0, len(syms), 200):
        part = syms[i:i + 200]
        try:
            raw = yf.download(part, period="1y", interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False)
        except Exception as e:  # noqa: BLE001
            log.info("美股第 %d 批失敗：%s", i // 200 + 1, e)
            continue
        for s_ in part:
            try:
                if dump(s_, names[s_], raw[s_][["Open", "High", "Low", "Close", "Volume"]].astype(float), 1e4, vu="萬股",
                        fname=us_file(s_), m="美股"):
                    ok += 1
            except Exception:  # noqa: BLE001
                pass
    for s_, n in US_INDEX.items():
        try:
            df = yf.download(s_, period="1y", interval="1d", progress=False, auto_adjust=False)
            df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
            if dump(s_, n, df[["Open", "High", "Low", "Close", "Volume"]].astype(float), 1e8, vu="", fname=us_file(s_), m="美股指數"):
                ok += 1
        except Exception as e:  # noqa: BLE001
            log.info("%s 失敗：%s", n, e)
    log.info("美股日 K：%d 檔", ok)
    return ok


def jk_kline(yf) -> int:
    """產業鏈地圖上的日本（.T）、韓國（.KS）公司"""
    items = {}
    try:
        for c in json.loads((BASE / "chain_data.json").read_text("utf-8"))["chains"]:
            for st in c["stages"]:
                for k, suf in (("jp", ".T"), ("kr", ".KS")):
                    for x in st.get(k, []):
                        items[f"{x[0]}{suf}"] = (k, x[0], x[1])
    except Exception as e:  # noqa: BLE001
        log.info("日韓清單讀取失敗：%s", e)
        return 0
    if not items:
        return 0
    ok = 0
    try:
        raw = yf.download(list(items), period="1y", interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False)
    except Exception as e:  # noqa: BLE001
        log.info("日韓日 K 失敗：%s", e)
        return 0
    for sym, (k, code, name) in items.items():
        try:
            if dump(sym, name, raw[sym][["Open", "High", "Low", "Close", "Volume"]].astype(float), 1e4, vu="萬股",
                    fname=f"{k}_{code}", m="日股" if k == "jp" else "韓股"):
                ok += 1
        except Exception:  # noqa: BLE001
            pass
    log.info("日韓日 K：%d／%d 檔", ok, len(items))
    return ok


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    import yfinance as yf
    from market_board import load_etf, load_universe
    uni = load_universe()
    for c, v in load_etf().items():
        uni.setdefault(c, v)
    for c, (n, m) in EXTRA.items():
        uni.setdefault(c, {"n": n, "m": m, "i": "ETF"})
    OUT.mkdir(parents=True, exist_ok=True)
    MKT.update({c: v["m"] for c, v in uni.items()})
    sym = {c: f"{c}.{'TW' if v['m'] == '上市' else 'TWO'}" for c, v in uni.items()}
    codes = list(sym)
    ok, t0 = 0, time.time()
    for i in range(0, len(codes), 200):
        part = codes[i:i + 200]
        for attempt in range(2):
            try:
                raw = yf.download([sym[c] for c in part], start=SINCE, interval="1d", group_by="ticker",
                                  progress=False, threads=True, auto_adjust=False)
                break
            except Exception as e:  # noqa: BLE001
                log.info("第 %d 批失敗：%s", i // 200 + 1, e)
                time.sleep(5)
        else:
            continue
        for c in part:
            try:
                if dump(c, uni[c]["n"], raw[sym[c]][["Open", "High", "Low", "Close", "Volume"]].astype(float), 1000):
                    ok += 1
            except Exception:  # noqa: BLE001
                pass
        log.info("進度 %d/%d（成功 %d）", min(i + 200, len(codes)), len(codes), ok)
    # 抓不到的再試另一個市場（上市／上櫃標錯，或剛轉板）
    miss = [c for c in codes if not (OUT / f"{c}.json").exists()]
    if miss:
        alt = {c: f"{c}.{'TWO' if sym[c].endswith('.TW') else 'TW'}" for c in miss}
        try:
            raw = yf.download(list(alt.values()), start=SINCE, interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False)
            fixed = 0
            for c in miss:
                try:
                    df = (raw[alt[c]] if len(miss) > 1 else raw)[["Open", "High", "Low", "Close", "Volume"]].astype(float)
                    MKT[c] = "上櫃" if alt[c].endswith("TWO") else "上市"
                    if dump(c, uni[c]["n"], df, 1000):
                        ok += 1
                        fixed += 1
                except Exception:  # noqa: BLE001
                    pass
            log.info("換市場重抓 %d 檔，補回 %d 檔", len(miss), fixed)
        except Exception as e:  # noqa: BLE001
            log.info("換市場重抓失敗：%s", e)
    for code, (s, n) in INDEX.items():
        try:
            df = yf.download(s, start=SINCE, interval="1d", progress=False, auto_adjust=False)
            df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
            if dump(code, n, df[["Open", "High", "Low", "Close", "Volume"]].astype(float), 1e8, vu=""):
                ok += 1
        except Exception as e:  # noqa: BLE001
            log.info("%s 失敗：%s", n, e)
    ok += us_kline(yf)
    ok += jk_kline(yf)
    (OUT.parent / "index.json").write_text(json.dumps({"t": f"{datetime.now():%Y-%m-%d %H:%M}", "n": ok}), "utf-8")
    log.info("日 K 完成：%d 檔，耗時 %.0f 秒", ok, time.time() - t0)
    if ok < 100:
        sys.exit(1)


if __name__ == "__main__":
    main()
