#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依序執行五個獨立篩網，並產生網站目錄檔 index.json。用法：python -m guru.run_all [TW] [US] [--force]
某一個篩網出錯不影響其他四個；有出錯時結束碼是 1，並保留那一個上次的結果。
--force：確定公司家數真的變少時，允許蓋掉上次結果。"""
import json
import sys

from .data.common import OUT, write_safe
from .engine import Shrunk, run

GURUS = ["buffett", "schloss", "templeton", "lynch", "hohn"]


def main() -> int:
    a = [x for x in sys.argv[1:] if not x.startswith("-")]
    bad = []
    for m in [x.upper() for x in a] or ["TW", "US"]:
        for g in GURUS:
            try:
                run(g, (m,), force="--force" in sys.argv)
            except Shrunk as e:
                bad.append(str(e))
            except Exception as e:  # noqa: BLE001
                bad.append(f"{g} {m} 出錯：{type(e).__name__} {e}")
    idx = []
    for g in GURUS:
        for m in ("tw", "us"):
            f = OUT / f"{g}_{m}.json"
            if f.exists():
                d = json.loads(f.read_text("utf-8"))
                idx.append({k: d[k] for k in ("guru", "id", "name", "market", "built", "asof", "price_date", "tested", "count")} | {"file": f.name})
    write_safe(OUT / "index.json", json.dumps(idx, ensure_ascii=False, indent=1).encode("utf-8"))
    for x in bad:
        print("⚠", x)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
