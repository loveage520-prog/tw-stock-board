#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
開機自動打開股市網頁 start_web.py（Windows 工作排程器：登入時＋平日 08:40）
==========================================================================
1. 等網路通（最多 10 分鐘）
2. 台股交易日的早上到收盤前（06:00–13:40）：啟動電腦版網頁（盤中每分鐘更新）並打開
   http://localhost:8765/pulse.html
3. 其他時間（收盤後、晚上、週末）：直接打開雲端版網頁（美股盤中也會自動更新）
4. 電腦版網頁已經在跑就不重複打開（避免 08:40 又多開一個分頁）
"""
import socket
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLOUD = "https://loveage520-prog.github.io/tw-stock-board/pulse.html"
PORT = 8765


def online() -> bool:
    try:
        urllib.request.urlopen("https://loveage520-prog.github.io/tw-stock-board/build.json", timeout=8).read(64)
        return True
    except Exception:  # noqa: BLE001
        return False


def running() -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def main():
    for _ in range(60):  # 開機時網路可能還沒連上：每 10 秒試一次，最多 10 分鐘
        if online():
            break
        time.sleep(10)
    else:
        return
    if running():
        return
    now = datetime.now()
    m = now.hour * 60 + now.minute
    if now.weekday() < 5 and 6 * 60 <= m <= 13 * 60 + 40:
        sys.path.insert(0, str(HERE))
        sys.argv = [str(HERE / "local_web.py")]
        import local_web
        local_web.main()  # 會自己打開瀏覽器
    else:
        webbrowser.open(CLOUD)


if __name__ == "__main__":
    main()
