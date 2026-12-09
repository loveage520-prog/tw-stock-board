#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
迷你走勢線資料 spark.py（盤後 daily 在日 K 之後執行）
從 kline_out/k/*.json 取每檔台股近 20 個交易日收盤價，給網頁清單畫小走勢線用
輸出：pulse_data/spark/spark.json  {"d": 最後日期, "s": {代號: [收盤價 ×20]}}
"""
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
K = BASE / "kline_out" / "k"
OUT = BASE / "pulse_data" / "spark"
N = 20


def main():
    out, last = {}, ""
    for f in K.glob("*.json"):
        if not (re.fullmatch(r"\d{4,6}[A-Z]?", f.stem) or f.stem in ("TAIEX", "OTC")):
            continue
        try:
            j = json.loads(f.read_text("utf-8"))
            c = [x for x in j.get("c_", [])[-N:] if x]
        except (ValueError, OSError):
            continue
        if len(c) >= 5:
            out[f.stem] = [round(x, 2) for x in c]
            last = max(last, (j.get("d") or [""])[-1])
    if not out:
        print("沒有日 K 資料，略過")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "spark.json").write_text(json.dumps({"d": last, "s": out}, separators=(",", ":")), "utf-8")
    print(f"迷你走勢線：{len(out)} 檔（到 {last}）")


if __name__ == "__main__":
    main()
