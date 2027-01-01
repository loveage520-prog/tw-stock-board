#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把產生好的頁面整理成 GitHub Pages 網站（site/ 資料夾）
  index.html  板塊資金流向（盤後：象限圖、排行、全球市場、籌碼營收期權、法人15日・美股、成交排行・漲跌停）
  pulse.html  台股盤中脈動（含盤中成交排行與漲跌停）
持股相關標示會由 publish_prep.py 拿掉。
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
# 常駐工作（盤中、美股）裡的 sync_site_src.sh 是啟動當時的版本：用剛抓到的 main 把它自己也換成最新版
if os.environ.get("GITHUB_ACTIONS"):
    subprocess.run("git fetch -q --depth 1 origin main && git checkout -q FETCH_HEAD -- cloud/sync_site_src.sh", shell=True, cwd=BASE, capture_output=True)
SITE = BASE / "site"
SITE.mkdir(exist_ok=True)
os.environ["SITE_LINKS"] = "1"

from datetime import datetime, timedelta, timezone  # noqa: E402
BUILT = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")  # 網頁產生時間（site.js 判斷有沒有新版）
HEAD = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' https://raw.githubusercontent.com; object-src 'none'; base-uri 'self'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="built" content="__BUILT__">
<meta name="theme-color" content="#F4F3F7" media="(prefers-color-scheme:light)">
<meta name="theme-color" content="#141120" media="(prefers-color-scheme:dark)">
<meta name="format-detection" content="telephone=no">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<script>try{{var t=JSON.parse(localStorage.getItem("tw_theme")||'""');if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@400;500;600;700;800&family=Noto+Sans+TC:wght@400;500;700;800&display=swap">
<link rel="stylesheet" href="ds.css">
<link rel="stylesheet" href="ws.css">
<link rel="stylesheet" href="app.css">
<link rel="expect" href="#ap-end" blocking="render">
{extra}<style>[hidden]{{display:none!important}}body{{margin:0}}</style>
</head>
<body>
""".replace("__BUILT__", BUILT)


# 程式放在頁尾同步執行，頁面排版（摘要卡片、收合…）在第一次畫面出現前就整理好；
# 搭配開頭的 <link rel="expect" href="#ap-end" blocking="render">：讀到 #ap-end 之前瀏覽器先不畫，畫面不會先出現再跳動
TAIL = """<script>window.AP_NOW=1</script>
<script src="kchart.js"></script>
<script src="stock.js"></script>
<script src="app.js"></script>
__HELP__<script src="site.js"></script>
<div id="ap-end" hidden></div>
</body>
</html>
"""
# 說明檔還沒取回時（執行中的工作正在換新版）先不引用，網頁照常產生
TAIL = TAIL.replace("__HELP__", '<script src="help.js"></script>\n' if (BASE / "help.js").exists() else "")


def theme_css(html: str) -> str:
    """各區塊原本只看手機的深色設定（prefers-color-scheme）；改成也聽網頁上的日間／夜間開關（html 的 data-theme）"""
    import re
    out, i = [], 0
    pat = re.compile(r"@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)\s*\{")
    while True:
        m = pat.search(html, i)
        if not m:
            out.append(html[i:])
            return "".join(out)
        j, depth = m.end(), 1
        while j < len(html) and depth:
            depth += {"{": 1, "}": -1}.get(html[j], 0)
            j += 1
        block = html[m.end():j - 1]
        out.append(html[i:m.start()])
        i = j
        if "data-theme" in block or "@" in block:  # 已經處理過、或裡面還有巢狀規則：維持原樣
            out.append(html[m.start():j])
            continue
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", block)

        def pre(sel: str, guard: str) -> str:
            res = []
            for x in sel.split(","):
                x = x.strip()
                if not x:
                    continue
                if x.startswith(":root"):
                    res.append(":root" + guard + x[5:])
                elif x.startswith("html"):
                    res.append("html" + guard + x[4:])
                else:
                    res.append(":root" + guard + " " + x)
            return ",".join(res)
        auto = "".join(pre(a, ':not([data-theme="light"])') + "{" + b + "}" for a, b in rules)
        dark = "".join(pre(a, '[data-theme="dark"]') + "{" + b + "}" for a, b in rules)
        out.append("@media (prefers-color-scheme:dark){" + auto + "}" + dark)


def frag(name: str) -> str:
    f = BASE / name
    return str(f) if f.exists() else "-"


def prep(kind: str, src: str, args: list[str], out: str, extra_head: str = "") -> None:
    if not (BASE / src).exists():
        print(f"略過 {out}：找不到 {src}")
        return
    tmp = SITE / f"_{out}"
    subprocess.run([sys.executable, str(BASE / "publish_prep.py"), kind, str(BASE / src), str(tmp), *args], check=True)
    body = tmp.read_text("utf-8")
    tmp.unlink()
    (SITE / out).write_text(HEAD.format(extra=extra_head) + theme_css(body) + "\n</body>\n</html>\n", "utf-8")
    print("→", out)


# 盤後・資金流向頁圖示
FLOW_ICON = ('<link rel="icon" type="image/png" sizes="32x32" href="icons/flow2-32.png">\n'
             '<link rel="apple-touch-icon" href="icons/flow2-180.png">\n'
             '<link rel="manifest" href="flow.webmanifest">\n'
             '<meta name="apple-mobile-web-app-title" content="資金流向">\n'
             '<title>資金流向</title>\n')
prep("flow", "sector_flow.html",
     [frag("market_board_fragment.html"), frag("post_board_fragment.html"), frag("extra_board_fragment.html"),
      frag("etf_board_fragment.html"), frag("us_live_fragment.html"), frag("morning_fragment.html"),
      frag("us_flow_fragment.html")], "index.html", FLOW_ICON)
# 盤中頁每 5 分鐘自動重新整理
# 盤中頁圖示：加到手機主畫面時顯示（iPhone 用 apple-touch-icon，Android 用 manifest）
PULSE_ICON = ('<link rel="icon" type="image/png" sizes="32x32" href="icons/pulse2-32.png">\n'
              '<link rel="apple-touch-icon" href="icons/pulse2-180.png">\n'
              '<link rel="manifest" href="pulse.webmanifest">\n'
              '<meta name="apple-mobile-web-app-title" content="盤中脈動">\n'
              '<title>盤中脈動</title>\n')
prep("pulse", "dashboard.html", [frag("market_board_fragment.html"), frag("us_live_fragment.html")], "pulse.html",
     PULSE_ICON)
# 個股・大盤、本益比位階分頁用的資料（stock.js 讀取）
WS = SITE / "ws"
WS.mkdir(exist_ok=True)
for src_, dst in (("pulse_data/board/live.json", "live.json"), ("pulse_data/pe/web.json", "pe.json"), ("pulse_data/snews/idx.json", "news.json"), ("pulse_data/spark/spark.json", "spark.json"), ("pulse_data/week/week.json", "week.json"), ("pulse_data/trend/latest.json", "trend.json")):
    if (BASE / src_).exists():
        shutil.copyfile(BASE / src_, WS / dst)
try:  # 美股約 550 檔報價：個股卡、搜尋、自選共用（ws/us.json）
    _u = json.loads((BASE / "pulse_data/us/latest.json").read_text("utf-8"))
    if _u.get("all"):
        (WS / "us.json").write_text(json.dumps({"d": _u["date"], "st": _u["state"], "tw": _u["tw"], "c": _u["acol"], "r": _u["all"], "th": _u["themes"]}, ensure_ascii=False, separators=(",", ":")), "utf-8")
except (OSError, ValueError, KeyError) as e:
    print("美股報價檔略過：", e)
try:
    import yaml
    cfg = yaml.safe_load((BASE / "pulse_config.yaml").read_text("utf-8")) or {}
    fc_ = BASE / "flow_config.yaml"  # 盤中頁的族群（含概念股）都要查得到成分股
    own_ = cfg.get("groups") or {}
    more_ = {k_: [str(x) for x in v_] for k_, v_ in (((yaml.safe_load(fc_.read_text("utf-8")) or {}).get("themes") or {}).items() if fc_.exists() else []) if k_ not in own_}
    (WS / "groups.json").write_text(json.dumps({"custom": {k: [str(x) for x in v] for k, v in own_.items()}, "more": more_}, ensure_ascii=False), "utf-8")
except Exception as e:  # noqa: BLE001
    print("族群設定讀取失敗：", e)
sys.path.insert(0, str(BASE))
import publish_prep as _pp  # noqa: E402
(WS / "idx.json").write_text(json.dumps(_pp.index_now(), ensure_ascii=False), "utf-8")
(SITE / "icons").mkdir(exist_ok=True)
for f in (BASE / "cloud" / "icons").glob("*.png"):
    shutil.copyfile(f, SITE / "icons" / f.name)
(SITE / "flow.webmanifest").write_text(json.dumps({
    "name": "板塊資金流向", "short_name": "資金流向", "start_url": "index.html", "display": "standalone",
    "background_color": "#F4F3F7", "theme_color": "#F4F3F7",
    "icons": [{"src": "icons/flow2-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icons/flow2-512.png", "sizes": "512x512", "type": "image/png"}]}, ensure_ascii=False), "utf-8")
(SITE / "pulse.webmanifest").write_text(json.dumps({
    "name": "盤中脈動", "short_name": "盤中", "start_url": "pulse.html", "display": "standalone",
    "background_color": "#F4F3F7", "theme_color": "#F4F3F7",
    "icons": [{"src": "icons/pulse2-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icons/pulse2-512.png", "sizes": "512x512", "type": "image/png"}]}, ensure_ascii=False), "utf-8")
shutil.copyfile(BASE / "kchart.js", SITE / "kchart.js")
shutil.copyfile(BASE / "cloud" / "ds.css", SITE / "ds.css")
shutil.copyfile(BASE / "cloud" / "ws.css", SITE / "ws.css")
shutil.copyfile(BASE / "stock.js", SITE / "stock.js")
shutil.copyfile(BASE / "site.js", SITE / "site.js")
shutil.copyfile(BASE / "app.js", SITE / "app.js")
if (BASE / "help.js").exists():
    shutil.copyfile(BASE / "help.js", SITE / "help.js")
shutil.copyfile(BASE / "cloud" / "app.css", SITE / "app.css")
# 產業鏈地圖（靜態內容，資料在 chain_data.json）
sys.path.insert(0, str(BASE))
import publish_prep  # noqa: E402  （SITE_LINKS=1 已設定，頁面連結為相對路徑）
chain = (BASE / "chain_template.html").read_text("utf-8").replace(
    "/*__DATA__*/null", (BASE / "chain_data.json").read_text("utf-8").replace("</", "<\\/"))
(SITE / "chain.html").write_text(
    HEAD.format(extra='<title>產業鏈地圖</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/flow2-32.png">\n'
                      '<link rel="apple-touch-icon" href="icons/flow2-180.png">\n')
    + publish_prep.mk_nav("chain", seg=False) + theme_css(chain) + "\n</body>\n</html>\n", "utf-8")
print("→ chain.html")
# AI 營收・獲利（資料由 ai_fin.py 產生）
af = BASE / "pulse_data" / "aifin" / "all.json"
if af.exists():
    page = (BASE / "ai_template.html").read_text("utf-8").replace("/*__DATA__*/null", af.read_text("utf-8").replace("</", "<\\/"))
    (SITE / "ai.html").write_text(
        HEAD.format(extra='<title>AI 營收</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/flow2-32.png">\n')
        + publish_prep.mk_nav("ai", seg=False) + theme_css(page) + "\n</body>\n</html>\n", "utf-8")
    print("→ ai.html")
# 趨勢篩選（資料：pulse_data/trend/latest.json → ws/trend.json，每天盤後由 trend_screen.py 產生）
if (BASE / "trend_template.html").exists():
    (SITE / "trend.html").write_text(
        HEAD.format(extra='<title>趨勢篩選</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/flow2-32.png">\n'
                          '<link rel="apple-touch-icon" href="icons/flow2-180.png">\n')
        + publish_prep.mk_nav("trend", seg=False) + theme_css((BASE / "trend_template.html").read_text("utf-8")) + "\n</body>\n</html>\n", "utf-8")
    print("→ trend.html")
# 小哥招式篩網（資料由家裡電腦每天跑完後上傳到 xiaoge-data 分支，網頁開啟時才讀，這裡只產生頁面）
if (BASE / "xiaoge_template.html").exists():
    (SITE / "xiaoge.html").write_text(
        HEAD.format(extra='<title>小哥招式篩網</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/flow2-32.png">\n'
                          '<link rel="apple-touch-icon" href="icons/flow2-180.png">\n')
        + publish_prep.mk_nav("xiaoge", seg=False) + theme_css((BASE / "xiaoge_template.html").read_text("utf-8")) + "\n</body>\n</html>\n", "utf-8")
    print("→ xiaoge.html")
# 五大師篩網（資料由「五大師篩網」工作產生，存在 guru-data 分支，網頁開啟時才讀）
if (BASE / "guru_template.html").exists():
    (SITE / "guru.html").write_text(
        HEAD.format(extra='<title>五大師篩網</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/flow2-32.png">\n'
                          '<link rel="apple-touch-icon" href="icons/flow2-180.png">\n')
        + publish_prep.mk_nav("guru", seg=False) + theme_css((BASE / "guru_template.html").read_text("utf-8")) + "\n</body>\n</html>\n", "utf-8")
    print("→ guru.html")
# 下周大事懶人包（資料：pulse_data/week/week.json → ws/week.json，每天盤後由 week_ahead.py 產生）
if (BASE / "week_template.html").exists():
    (SITE / "week.html").write_text(
        HEAD.format(extra='<title>下周大事懶人包</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/pulse2-32.png">\n'
                          '<link rel="apple-touch-icon" href="icons/pulse2-180.png">\n')
        + publish_prep.mk_nav("week", seg=False) + theme_css((BASE / "week_template.html").read_text("utf-8")) + "\n</body>\n</html>\n", "utf-8")
    print("→ week.html")
# 自選股（清單存在使用者自己的瀏覽器；畫面由 app.js 產生）
(SITE / "watch.html").write_text(
    HEAD.format(extra='<title>自選股</title>\n<link rel="icon" type="image/png" sizes="32x32" href="icons/pulse2-32.png">\n'
                      '<link rel="apple-touch-icon" href="icons/pulse2-180.png">\n')
    + publish_prep.mk_nav("watch", seg=False) + '<main class="wl" id="watchApp"><div class="ap-skel"><i></i><i></i><i></i></div></main>' + "\n</body>\n</html>\n", "utf-8")
print("→ watch.html")
if (BASE / "markets_data.js").exists():
    shutil.copyfile(BASE / "markets_data.js", SITE / "markets_data.js")
(SITE / ".nojekyll").write_text("", "utf-8")

# 所有頁面的結尾換成 TAIL（程式＋畫面就緒標記）
for _f in SITE.glob("*.html"):
    _t = _f.read_text("utf-8")
    _i = _t.rfind("</body>")
    if _i > 0 and 'id="ap-end"' not in _t:
        _f.write_text(_t[:_i].rstrip("\n") + "\n" + TAIL, "utf-8")

# 程式與樣式的網址加上內容指紋（app.css?v=…）：改版後手機一定抓新檔，不會被 10 分鐘快取卡在舊版
import hashlib  # noqa: E402
_as = [f for f in ("ds.css", "ws.css", "app.css", "kchart.js", "stock.js", "app.js", "help.js", "site.js", "markets_data.js") if (SITE / f).exists()]
_av = {f: hashlib.md5((SITE / f).read_bytes()).hexdigest()[:8] for f in _as}
CODE = hashlib.md5("".join(v for f, v in _av.items() if f != "markets_data.js").encode()).hexdigest()[:8]
for _f in SITE.glob("*.html"):
    _t = _f.read_text("utf-8")
    for _a, _v in _av.items():
        _t = _t.replace(f'href="{_a}"', f'href="{_a}?v={_v}"').replace(f'src="{_a}"', f'src="{_a}?v={_v}"')
    _f.write_text(_t.replace('<meta name="built"', f'<meta name="code" content="{CODE}">\n<meta name="built"', 1), "utf-8")

# 最後才寫：網頁都產生好了，site.js 看到新時間才會重新載入
# h＝網頁內容的指紋（不含產生時間）：內容真的變了才會讓開著的網頁重新載入，收盤後或資料沒變就不會閃
_h = hashlib.md5()
for _f in sorted(SITE.glob("*.html")) + sorted((SITE / "ws").glob("*.json")):
    _h.update(_f.read_bytes().replace(BUILT.encode(), b""))
# off＝近兩周的休市日：網頁提醒條和看門狗用，休市日不會誤報「沒更新」
_off = {"tw": [], "us": []}
try:
    for _x in json.loads((BASE / "pulse_data/week/week.json").read_text("utf-8")).get("notes", []):
        if _x["t"].startswith("休市"):
            _off["us" if _x["m"] == "美股" else "tw"].append(_x["d"])
except (OSError, ValueError, KeyError):
    pass
(SITE / "build.json").write_text(json.dumps({"t": BUILT, "c": CODE, "h": _h.hexdigest()[:16], "off": _off}), "utf-8")
