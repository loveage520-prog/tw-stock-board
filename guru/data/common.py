# -*- coding: utf-8 -*-
"""資料層共用工具。這裡只處理「資料」，不放任何一位大師的選股規則。"""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "guru_data" / "cache"     # 抓回來的資料
OUT = ROOT / "guru_data" / "out"         # 篩選結果（網站讀這裡）
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def num(v):
    """轉成數字；空白、破折號、NaN 一律回 None（不補 0）"""
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    if re.fullmatch(r"\(.*\)", s):
        s = "-" + s[1:-1]
    try:
        x = float(s)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def save(name: str, obj) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    return write_safe(CACHE / name, gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), mtime=0))


def write_safe(f: Path, data: bytes) -> Path:
    """先寫暫存檔再換上去：中途斷電、關視窗都不會留下寫一半的檔。OneDrive 正在同步時會短暫鎖檔，等一下再試"""
    f.parent.mkdir(parents=True, exist_ok=True)
    t = f.with_name(f.name + ".tmp")
    t.write_bytes(data)
    for i in range(6):
        try:
            os.replace(t, f)
            return f
        except PermissionError:
            time.sleep(1 + i)
    raise RuntimeError(f"{f.name} 被別的程式鎖住，請關掉後再跑一次")


def load(name: str, default=None):
    f = CACHE / name
    if not f.exists():
        return default
    try:
        return json.loads(gzip.decompress(f.read_bytes()).decode("utf-8"))
    except (OSError, EOFError, ValueError) as e:      # 檔案壞了：當成沒有，重新抓
        print(f"{name} 損壞（{type(e).__name__}），這次重新抓")
        return default


def yahoo_weekly(tickers: list[str], log, chunk: int = 100, years: int = 5) -> dict:
    """Yahoo 週線（收盤已還原分割、未還原現金股利）。
    回傳 {代號: {"d": [日期], "c": [收盤], "v": 近 4 週平均日成交量, "div12": 近一年現金股利, "split": [[日期, 倍數]]}}"""
    import warnings

    import yfinance as yf
    warnings.filterwarnings("ignore")
    out: dict = {}

    def grab(part):
        df = yf.download(part, period=f"{years}y", interval="1wk", auto_adjust=False, actions=True,
                         group_by="ticker", threads=True, progress=False)
        if df is None or df.empty:
            return
        for t in part:
            try:
                x = df[t]
            except KeyError:
                continue
            x = x[x["Close"].notna()]
            if len(x) < 4:
                continue
            last = x.index[-1]
            vol = x["Volume"].iloc[-5:-1].mean() / 5
            div = x["Dividends"][x.index > last - __import__("pandas").Timedelta(days=364)].sum() if "Dividends" in x else 0
            sp = [[f"{i:%Y-%m-%d}", float(v)] for i, v in x["Stock Splits"].items() if v and v == v] if "Stock Splits" in x else []
            out[t] = {"d": [f"{i:%Y%m%d}" for i in x.index], "c": [round(float(v), 4) for v in x["Close"]],
                      "v": None if vol != vol else round(float(vol)), "div12": round(float(div), 4), "split": sp}

    for rnd in range(3):  # Yahoo 偶爾漏檔，缺的再補兩輪
        todo = [t for t in tickers if t not in out]
        if not todo or (rnd and len(todo) > len(tickers) * 0.6):
            if rnd and todo:
                time.sleep(60)
        for i in range(0, len(todo), chunk):
            try:
                grab(todo[i:i + chunk])
            except Exception as e:  # noqa: BLE001
                log.info("  Yahoo 第 %d 批失敗：%s", i // chunk, str(e)[:120])
            time.sleep(1.5)
        log.info("Yahoo 第 %d 輪：%d / %d", rnd + 1, len(out), len(tickers))
        if len(out) >= len(tickers) * 0.99:
            break
        time.sleep(20)
    return out
