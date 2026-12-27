#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
電腦版網頁 local_web.py：在自己電腦上跑「跟雲端一模一樣」的網站，但盤中每 1 分鐘更新
============================================================================
1. 從 GitHub 下載最新版程式（main）與資料（data 分支），放在 web_src\\
2. 在背景執行盤中脈動（每分鐘）與全市場掃描（每 5 分鐘）
3. 每分鐘重建網站，用本機網頁伺服器提供：http://localhost:8765/pulse.html
   （網頁會自動偵測新版並重新整理，跟雲端版一樣）
・電腦版不推播：用的是 GitHub 上的設定檔（推播金鑰是空白），推播交給雲端
・收盤後 15 分鐘自動結束（網頁會自動改連雲端版）；重複啟動只會打開瀏覽器，不會跑兩份
・自動同步：每 10 分鐘檢查 GitHub 上的最新程式，雲端版改了，電腦版也跟著更新
  （掃描程式有改就重新啟動；本程式自己有改就整個重新啟動）
用法：python local_web.py           盤中執行
      python local_web.py --once    只下載＋建一次網站（非交易時段看看用）
"""
from __future__ import annotations

import argparse
import functools
import http.server
import io
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "web_src"
PORT = 8765
URL = f"http://localhost:{PORT}/pulse.html"
REPO = "https://codeload.github.com/loveage520-prog/tw-stock-board/zip/refs/heads/"
RAW = "https://raw.githubusercontent.com/loveage520-prog/tw-stock-board/data/"
SYNC_MIN = 10  # 幾分鐘同步一次
# 盤中要跟著雲端更新的小資料（美股、新聞、本益比）：直接從 data 分支抓，不用重下整包
DATA_FILES = ["pulse_data/snews/idx.json", "pulse_data/pe/web.json", "pulse_data/us/latest.json",
              "pulse_data/_pages/us_live_fragment.html", "pulse_data/_pages/us_flow_fragment.html",
              "pulse_data/_pages/morning_fragment.html", "pulse_data/week/week.json", "pulse_data/trend/latest.json"]
CHILD_SRC = {"market_pulse.py": ("market_pulse.py", "sector_flow.py"),
             "market_board.py": ("market_board.py", "market_board_template.html")}
LOGS = HERE / "pulse_data" / "logs"
NOWIN = 0x08000000 if os.name == "nt" else 0  # Windows：子程式不開黑色視窗
log = logging.getLogger("local_web")


def port_busy() -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def download(branch: str) -> zipfile.ZipFile:
    log.info("下載 %s …", branch)
    with urllib.request.urlopen(REPO + branch, timeout=180) as r:
        return zipfile.ZipFile(io.BytesIO(r.read()))


def extract(z: zipfile.ZipFile, dest: Path, keep: tuple = ()) -> set:
    """把 zip 解到 dest（zip 裡第一層是「專案-分支」資料夾，去掉）；回傳內容有變的檔案"""
    changed = set()
    for info in z.infolist():
        parts = info.filename.split("/", 1)
        if len(parts) < 2 or not parts[1] or info.is_dir():
            continue
        rel = parts[1]
        if ".." in rel.split("/") or rel.startswith("/"):
            continue  # 防止壓縮檔路徑跳出資料夾
        if any(rel.startswith(k) for k in keep) and (dest / rel).exists():
            continue
        out = dest / rel
        data = z.read(info)
        if out.exists() and out.read_bytes() == data:
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        changed.add(rel)
    return changed


def prepare() -> None:
    """下載最新程式與資料；data 分支的 _pages 複製到根目錄（跟雲端 data_pull.sh 一樣）"""
    SRC.mkdir(exist_ok=True)
    extract(download("main"), SRC)
    try:
        extract(download("data"), SRC)
    except Exception as e:  # noqa: BLE001
        log.warning("資料下載失敗（用上次的資料）：%s", e)
    pages = SRC / "pulse_data" / "_pages"
    if pages.exists():
        for f in pages.iterdir():
            if f.is_file():
                shutil.copyfile(f, SRC / f.name)


def sync_code(procs: dict) -> bool:
    """下載最新程式；回傳 True 表示本程式自己有新版（要整個重新啟動）"""
    try:
        z = download("main")
    except Exception as e:  # noqa: BLE001
        log.info("同步程式失敗（下次再試）：%s", e)
        return False
    changed = extract(z, SRC)
    if changed:
        log.info("程式已更新：%s", "、".join(sorted(changed))[:300])
    for name, files in CHILD_SRC.items():  # 常駐的掃描程式有改：換新版重新啟動
        p = procs.get(name)
        if p and p.poll() is None and any(f in changed for f in files):
            p.terminate()
            procs[name] = start(name, "local_pulse" if name == "market_pulse.py" else "local_board")
            log.info("%s 已換成新版", name)
    sw = SRC / "start_web.py"  # 開機啟動程式也跟著更新
    if sw.exists() and (not (HERE / "start_web.py").exists() or sw.read_bytes() != (HERE / "start_web.py").read_bytes()):
        shutil.copyfile(sw, HERE / "start_web.py")
    new = SRC / "local_web.py"
    return new.exists() and new.read_bytes() != Path(__file__).read_bytes()


def sync_data() -> None:
    for rel in DATA_FILES:
        try:
            with urllib.request.urlopen(RAW + rel, timeout=30) as r:
                data = r.read()
            out = SRC / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            if rel.startswith("pulse_data/_pages/"):
                (SRC / Path(rel).name).write_bytes(data)
        except Exception:  # noqa: BLE001
            pass


def restart_self(procs: dict, httpd) -> None:
    """本程式有新版：先存新版、關掉掃描與網頁伺服器，再用新版重新啟動"""
    shutil.copyfile(SRC / "local_web.py", Path(__file__))
    for p in procs.values():
        if p.poll() is None:
            p.terminate()
    httpd.shutdown()
    httpd.server_close()
    log.info("電腦版網頁程式有新版，重新啟動")
    subprocess.Popen([sys.executable, str(Path(__file__)), "--resume"], cwd=HERE, creationflags=NOWIN)


def build() -> bool:
    r = subprocess.run([sys.executable, str(SRC / "cloud" / "build_site.py")], cwd=SRC, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
    if r.returncode:
        log.warning("網站建立失敗：%s", (r.stderr or r.stdout)[-400:])
    return r.returncode == 0


def serve():
    handler = functools.partial(Quiet, directory=str(SRC / "site"))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)  # 只開給本機
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # 不要每個請求都記一行
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def start(script: str, name: str) -> subprocess.Popen:
    f = open(LOGS / f"{name}_{datetime.now():%Y%m%d}.log", "a", encoding="utf-8")
    return subprocess.Popen([sys.executable, script, "--auto", "--no-browser"] if script == "market_pulse.py" else [sys.executable, script, "--auto"],
                            cwd=SRC, stdout=f, stderr=subprocess.STDOUT, creationflags=NOWIN,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S",
                        handlers=[logging.FileHandler(LOGS / f"local_web_{datetime.now():%Y%m%d}.log", encoding="utf-8")]
                        + ([logging.StreamHandler(sys.stdout)] if sys.stdout else []))
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--resume", action="store_true", help="自動更新後重新啟動用：不重下資料、不重開瀏覽器")
    a = ap.parse_args()
    if a.resume:
        for _ in range(20):  # 等舊版放開連接埠
            if not port_busy():
                break
            time.sleep(1)
    if port_busy():
        log.info("電腦版網頁已經在執行，直接打開瀏覽器")
        webbrowser.open(URL)
        return
    if not a.resume:
        prepare()
    build()
    httpd = serve()
    log.info("電腦版網頁：%s", URL)
    if a.once:
        webbrowser.open(URL)
        log.info("只建一次網站；10 分鐘後關閉網頁伺服器")
        time.sleep(600)
        return
    procs = {"market_pulse.py": start("market_pulse.py", "local_pulse"), "market_board.py": start("market_board.py", "local_board")}
    if not a.resume:  # 一建好就打開（開盤前先看前一天的資料，開盤後每分鐘更新）
        webbrowser.open(URL)
    ended, last_sync = None, time.time()
    while True:
        time.sleep(60)
        if time.time() - last_sync >= SYNC_MIN * 60:
            last_sync = time.time()
            if sync_code(procs):
                restart_self(procs, httpd)
                return
            sync_data()
        build()
        if all(p.poll() is not None for p in procs.values()):
            ended = ended or time.time()
            if time.time() - ended > 15 * 60:  # 收盤後再保留 15 分鐘讓你看收盤結果
                log.info("收盤，結束")
                break


if __name__ == "__main__":
    main()
