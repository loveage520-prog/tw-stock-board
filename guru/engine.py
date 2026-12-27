# -*- coding: utf-8 -*-
"""共用外殼：讀設定、跑完整個市場、輸出 JSON。
本檔不含任何選股規則；規則只寫在各大師自己的資料夾，五個資料夾之間不互相引用。

每個大師的 screen.py 要提供：ID、NAME、evaluate(c, cfg) → dict 或 None
  {"checks": [check(...), ...], "target": 目標買價或 None, "level": 標籤, "sort": 排序值, "show": {欄名: 值}, "ask": [人工問題]}
狀態：
  hit     條件全部符合
  manual  財報條件全部符合，但規則要求人工判斷後才算通過（霍恩的壁壘）
  wait    品質全部符合，只差價格（且離目標價不太遠）
  pending 沒有任何一項不符合，但有資料缺漏，不能當成符合
"""
from __future__ import annotations

import importlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .data.common import OUT, write_safe

HERE = Path(__file__).resolve().parent


def check(name, ok, value, need, kind="quality"):
    """kind：quality 品質、price 價格、bonus 加分（不影響結果）。ok=None 代表資料不足"""
    return {"k": name, "ok": None if ok is None else bool(ok), "v": value, "need": need, "g": kind}


def status(r: dict, cfg: dict, price) -> str | None:
    ck = r["checks"]
    q = [c["ok"] for c in ck if c["g"] == "quality"]
    p = [c["ok"] for c in ck if c["g"] == "price"]
    if False in q:
        return None
    if False in p:
        t = r.get("target")
        near = t and price and price <= t * cfg.get("wait_max_ratio", 1.3)
        return "wait" if near and None not in q else None
    if None in q or None in p:
        return "pending"
    return "manual" if r.get("needs_manual") else "hit"


class Shrunk(RuntimeError):
    """這次能檢查的公司比上次少很多：多半是資料沒抓齊，不可以蓋掉上次的好結果"""


ORDER = {"hit": 0, "manual": 1, "wait": 2, "pending": 3}


def run(guru: str, markets=("TW", "US"), quiet=False, force=False) -> dict:
    from .data.company import load_companies
    mod = importlib.import_module(f"guru.{guru}.screen")
    cfg_all = yaml.safe_load((HERE / guru / "settings.yaml").read_text("utf-8"))
    res = {}
    for mk in markets:
        cs, meta = load_companies(mk)
        dst, prev = OUT / f"{guru}_{mk.lower()}.json", {}
        if not cs:
            if dst.exists():
                raise Shrunk(f"{mod.NAME} {mk}：這次沒有可用資料，保留上次結果")
            print(f"{mod.NAME} {mk}：沒有資料，略過")
            continue
        if dst.exists() and not force:
            try:                          # 跟上次比：家數突然掉很多就不蓋
                prev = json.loads(dst.read_text("utf-8"))
            except ValueError:
                prev = {}
            if prev.get("src", meta.get("src")) == meta.get("src") and len(cs) < prev.get("universe", 0) * .8:
                raise Shrunk(f"{mod.NAME} {mk}：這次只有 {len(cs)} 家可檢查，上次 {prev['universe']} 家，保留上次結果")
        cfg = {**cfg_all.get("common", {}), **cfg_all.get(mk.lower(), {})}
        rows, funnel, seen = [], {}, 0
        for c in cs:
            if (c["liq"] or 0) < cfg["min_daily_turnover"] or c["price"] < cfg.get("min_price", 0):
                continue
            r = mod.evaluate(c, cfg)
            if r is None:
                continue
            seen += 1
            for x in r["checks"]:
                f = funnel.setdefault(x["k"], [0, 0, 0])
                f[0 if x["ok"] else 2 if x["ok"] is None else 1] += 1
            st = status(r, cfg, c["price"])
            if st is None:
                continue
            if c.get("stale"):      # 財報與股價對不起來：一律降為缺資料
                st = "pending"
            rows.append({"c": c["code"], "n": c["name"], "m": c["board"], "ind": c["sector"], "st": st, "lv": r.get("level"),
                         "px": c["price"], "tgt": r.get("target"), "mcap": c["mcap"], "tr": c["trend"], "ck": r["checks"],
                         "show": r.get("show", {}), "flag": c["flags"] + r.get("flags", []), "_s": r.get("sort") or 0})
        if prev.get("config") == cfg and prev.get("src") == meta.get("src") and seen < prev.get("tested", 0) * .7:
            raise Shrunk(f"{mod.NAME} {mk}：這次只檢查得了 {seen} 家，上次 {prev['tested']} 家，多半是股價或成交量沒抓齊，保留上次結果")
        rows.sort(key=lambda x: (ORDER[x["st"]], x["_s"]))
        for x in rows:
            x.pop("_s")
        out = {"guru": guru, "id": mod.ID, "name": mod.NAME, "market": mk, "ask": mod.ASK, "note": mod.NOTE,
               "built": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"), **meta, "universe": len(cs), "tested": seen,
               "count": {s: sum(1 for x in rows if x["st"] == s) for s in ORDER}, "funnel": funnel, "config": cfg, "rows": rows}
        write_safe(dst, json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        res[mk] = out
        if not quiet:
            print(f"{mod.NAME} {mk}：檢查 {seen} 家 → " + "、".join(f"{k} {v}" for k, v in out["count"].items()))
    return res


def cli(guru: str):
    a = [x.upper() for x in sys.argv[1:]]
    run(guru, tuple(a) or ("TW", "US"))
