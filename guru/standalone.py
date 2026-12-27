#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""產生可離線開啟的單一網頁（資料直接放在檔案裡）。用法：python -m guru.standalone [輸出檔]"""
import json
import sys
from pathlib import Path

from .data.common import OUT, ROOT


def main():
    dst = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "guru_data" / "五大師篩網.html"
    data = {f.name: json.loads(f.read_text("utf-8")) for f in OUT.glob("*.json")}
    page = (ROOT / "guru_template.html").read_text("utf-8").replace("/*__GURU_DATA__*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    css = (ROOT / "cloud" / "ds.css").read_text("utf-8")
    dst.write_text('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>五大師篩網</title><style>'
                   + css + "body{margin:0;background:var(--ds-bg);color:var(--ds-fg);font-family:var(--ds-font)}</style></head><body>" + page + "</body></html>", "utf-8")
    print("→", dst)


if __name__ == "__main__":
    main()
