#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依序執行五個獨立篩網，並產生網站目錄檔 index.json。用法：python -m guru.run_all [TW] [US]"""
import json
import sys
from pathlib import Path

from .data.common import OUT
from .engine import run

GURUS = ["buffett", "schloss", "templeton", "lynch", "hohn"]


def main():
    mk = tuple(x.upper() for x in sys.argv[1:]) or ("TW", "US")
    for g in GURUS:
        run(g, mk)
    idx = []
    for g in GURUS:
        for m in ("tw", "us"):
            f = OUT / f"{g}_{m}.json"
            if f.exists():
                d = json.loads(f.read_text("utf-8"))
                idx.append({k: d[k] for k in ("guru", "id", "name", "market", "built", "asof", "price_date", "tested", "count")} | {"file": f.name})
    Path(OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
