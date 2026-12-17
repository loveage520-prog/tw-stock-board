#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
下周大事懶人包 week_ahead.py（盤後 daily 執行，只要十幾個請求）
=================================================================
本周、下周（週一～週五）各整理一份：
・美國與主要國家重要經濟數據（那斯達克經濟行事曆；時間換成台灣時間）
・美股財報（那斯達克財報行事曆；市值 200 億美元以上或產業鏈裡的公司），附台灣相關供應鏈
・台股法說會（公開資訊觀測站），附最新月營收年增率、本益比位階
・台股除權息（證交所除權除息預告表）
・休市日（證交所開休市日期、美股休市表）、台指期結算日
輸出：pulse_data/week/week.json
"""
from __future__ import annotations

import html
import json
import math
import unicodedata
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

BASE = Path(__file__).resolve().parent
OUT = BASE / "pulse_data" / "week"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept": "application/json, text/plain, */*"}
S = requests.Session()
S.headers.update(UA)

# 美股休市（NYSE 公告）：日期 → 名稱；半天交易另列
US_HOLIDAYS = {
    "2026-01-01": "元旦", "2026-01-19": "馬丁路德金恩紀念日", "2026-02-16": "總統日", "2026-04-03": "耶穌受難日",
    "2026-05-25": "陣亡將士紀念日", "2026-06-19": "六月節", "2026-07-03": "獨立紀念日（補假）", "2026-09-07": "勞動節",
    "2026-11-26": "感恩節", "2026-12-25": "聖誕節",
    "2027-01-01": "元旦", "2027-01-18": "馬丁路德金恩紀念日", "2027-02-15": "總統日", "2027-03-26": "耶穌受難日",
    "2027-05-31": "陣亡將士紀念日", "2027-06-18": "六月節（補假）", "2027-07-05": "獨立紀念日（補假）", "2027-09-06": "勞動節",
    "2027-11-25": "感恩節", "2027-12-24": "聖誕節（補假）",
}
US_HALF = {"2026-11-27": "感恩節隔天提早收盤（台灣時間 02:00 收）", "2026-12-24": "聖誕夜提早收盤（台灣時間 02:00 收）",
           "2027-11-26": "感恩節隔天提早收盤（台灣時間 02:00 收）"}

# 重要經濟數據：英文關鍵字 → (中文名稱, 重要度 3＝最重要)
ECON = [
    (r"Fed Interest Rate Decision|FOMC Statement|Interest Rate Decision.*Fed", "美國聯準會利率決策", 3),
    (r"FOMC Press Conference|Powell|Fed Chair", "聯準會主席記者會／談話", 3),
    (r"FOMC.*Minutes|Fed.*Minutes", "聯準會會議紀要", 3),
    (r"Nonfarm Payrolls", "美國非農就業人數", 3), (r"^Unemployment Rate", "美國失業率", 3),
    (r"^Core CPI|^CPI", "美國消費者物價指數 CPI", 3), (r"^Core PPI|^PPI", "美國生產者物價指數 PPI", 2),
    (r"Core PCE|PCE Price", "美國 PCE 物價指數（聯準會最看重的通膨指標）", 3),
    (r"^GDP", "美國 GDP 經濟成長率", 3), (r"Retail Sales", "美國零售銷售", 2),
    (r"ISM Manufacturing PMI", "美國 ISM 製造業指數", 2), (r"ISM Non-Manufacturing|ISM Services", "美國 ISM 服務業指數", 2),
    (r"Initial Jobless Claims", "美國初領失業救濟金人數", 1), (r"JOLTS", "美國職位空缺 JOLTS", 2),
    (r"CB Consumer Confidence", "美國諮商會消費者信心", 1), (r"Michigan Consumer Sentiment", "美國密大消費者信心", 1),
    (r"Durable Goods", "美國耐久財訂單", 1), (r"Industrial Production", "美國工業生產", 1),
    (r"Existing Home Sales", "美國成屋銷售", 1), (r"New Home Sales", "美國新屋銷售", 1), (r"Pending Home Sales", "美國成屋待完成銷售", 1),
    (r"Personal Income|Personal Spending", "美國個人所得／支出", 1), (r"ADP Nonfarm", "美國 ADP 就業人數", 2),
]
OTHER = [("Japan", r"BoJ Interest Rate|BoJ Press", "日本央行利率決策", 3), ("Euro Zone", r"Interest Rate Decision|Deposit Facility", "歐洲央行利率決策", 3),
         ("China", r"^GDP|Industrial Production|Retail Sales|^CPI|Exports", "中國{}", 2), ("Japan", r"^CPI|National Core CPI", "日本 CPI", 1)]


DEAD: dict = {}  # 網站連續失敗次數；連續 3 次就不再呼叫（避免被擋時一直等）


def get(url, **kw):
    host = url.split("/")[2]
    for i in range(2):
        if DEAD.get(host, 0) >= 3:
            return None
        try:
            r = S.get(url, timeout=20, **kw)
            if r.status_code == 200:
                DEAD[host] = 0
                return r
            DEAD[host] = DEAD.get(host, 0) + 1
        except Exception as e:  # noqa: BLE001
            DEAD[host] = DEAD.get(host, 0) + 1
            print("  失敗", url[:80], type(e).__name__, flush=True)
        time.sleep(2 + i * 3)
    return None


def money(s: str) -> float | None:
    s = (s or "").replace("$", "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def weeks(today: date) -> dict:
    mon = today - timedelta(days=today.weekday())
    return {"this": [mon + timedelta(days=i) for i in range(5)], "next": [mon + timedelta(days=7 + i) for i in range(5)]}


def econ(d: date) -> list:
    r = get(f"https://api.nasdaq.com/api/calendar/economicevents?date={d}")
    if not r:
        return None
    try:
        rows = (r.json().get("data") or {}).get("rows") or []
    except ValueError:
        return None
    out = []
    for x in rows:
        ev, ct = html.unescape(x.get("eventName") or "").strip(), x.get("country") or ""
        hit = None
        if ct == "United States":
            for pat, zh, lv in ECON:
                if re.search(pat, ev, re.I):
                    hit = (zh + ("（核心）" if ev.lower().startswith("core") else ""), lv)
                    break
        else:
            for c2, pat, zh, lv in OTHER:
                if ct == c2 and re.search(pat, ev, re.I):
                    hit = (zh.format(ev) if "{}" in zh else zh, lv)
                    break
        if not hit:
            continue
        tw = ""
        if re.fullmatch(r"\d{1,2}:\d{2}", x.get("gmt") or ""):  # 欄位名叫 gmt，實際是美東時間：換成台灣時間（自動處理夏令時間）
            h, m = map(int, x["gmt"].split(":"))
            t = datetime(d.year, d.month, d.day, h, m, tzinfo=ZoneInfo("America/New_York")).astimezone(ZoneInfo("Asia/Taipei"))
            tw = f"{t:%m/%d %H:%M}"
        clean = lambda v: re.sub(r"&nbsp;|\s", "", html.unescape(v or ""))  # noqa: E731
        out.append({"d": str(d), "tw": tw, "c": ct, "ev": ev, "zh": hit[0], "lv": hit[1],
                    "cons": clean(x.get("consensus")), "prev": clean(x.get("previous")), "act": clean(x.get("actual"))})
    # 同一天同名稱的（例如 CPI 年增、月增）合併
    seen, res = set(), []
    for e in sorted(out, key=lambda e: (-e["lv"], e["tw"])):
        k = (e["zh"], e["tw"][:5])
        if k in seen:
            continue
        seen.add(k)
        res.append(e)
    return res


def us_chain() -> tuple[dict, dict]:
    """產業鏈：美股代號 → 台灣相關公司；美股代號 → 中文名"""
    try:
        cd = json.loads((BASE / "chain_data.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}, {}
    rel, zh = {}, {}
    for ch in cd.get("chains", []):
        tws = [t for st in ch.get("stages", []) for t in st.get("tw", [])]
        for st in ch.get("stages", []):
            for u in st.get("us", []):
                zh.setdefault(u[0], u[1])
                lst = rel.setdefault(u[0], {"chains": [], "tw": []})
                if ch["name"].split("（")[0] not in lst["chains"]:
                    lst["chains"].append(ch["name"].split("（")[0])
                for t in (st.get("tw") or tws)[:6]:
                    if t[0] not in [x[0] for x in lst["tw"]]:
                        lst["tw"].append([t[0], t[1]])
    return rel, zh


def earnings(d: date, rel: dict, zh: dict) -> list:
    r = get(f"https://api.nasdaq.com/api/calendar/earnings?date={d}")
    if not r:
        return None
    try:
        rows = (r.json().get("data") or {}).get("rows") or []
    except ValueError:
        return None
    out = []
    for x in rows:
        sym, cap = x.get("symbol", ""), money(x.get("marketCap"))
        if not sym or not ((cap and cap >= 2e10) or sym in rel):
            continue
        tm = {"time-pre-market": "盤前（台灣時間約 19:00–21:30）", "time-after-hours": "盤後（台灣時間隔天約 05:00）"}.get(x.get("time"), "時間未定")
        eps, last = money(x.get("epsForecast")), money(x.get("lastYearEPS"))
        try:
            sur = float(str(x.get("surprise") or "").replace("%", ""))
        except ValueError:
            sur = None
        out.append({"d": str(d), "s": sym, "n": x.get("name", ""), "zh": zh.get(sym, ""), "cap": cap, "t": tm, "tk": x.get("time") or "",
                    "act": money(x.get("eps")), "sur": sur,
                    "eps": eps, "last": last, "yoy": round(eps / last - 1, 3) if eps is not None and last and last > 0 else None,
                    "ests": x.get("noOfEsts") or "", "q": x.get("fiscalQuarterEnding") or "", "rel": rel.get(sym)})
    return sorted(out, key=lambda e: -(e["cap"] or 0))


PDF_URL = "https://mopsov.twse.com.tw/nas/STR/"
TPE = ZoneInfo("Asia/Taipei")
# 法說會後新聞：標題有這些字的排前面
HOT = r"法說|展望|看好|明年|2027|第四季|Q4|毛利|營收|訂單|接單|產能|擴產|資本支出|指引|財測|出貨|營運|成長|獲利|EPS|殖利率"
# 簡報摘錄：句子要有這些字，而且最好有數字
KEY = r"展望|預期|預估|目標|Outlook|Guidance|毛利率|營業利益率|營收|成長|年增|產能|擴產|資本支出|訂單|市占|第四季|明年|2027|AI"


def cnyes_search(q: str, t0: float, t1: float) -> list:
    """鉅亨網關鍵字搜尋，回傳 t0～t1 之間的新聞（排除公司公告）"""
    r = get("https://ess.api.cnyes.com/ess/api/v1/news/keyword", params={"q": q, "limit": 30, "page": 1})
    out = []
    try:
        for x in ((r.json().get("data") or {}).get("items") or []) if r else []:
            ts = x.get("publishAt") or 0
            cats = "".join(c.get("name", "") for c in (x.get("category") or []))
            if not (t0 <= ts <= t1) or "公告" in cats:
                continue
            t = re.sub("<[^>]+>", "", html.unescape(x.get("title") or "")).strip()
            sm = re.sub(r"\s+", " ", re.sub("<[^>]+>", "", html.unescape(x.get("summary") or ""))).strip()
            out.append({"id": x.get("newsId"), "t": t, "s": sm[:160], "ts": ts})
    except (ValueError, AttributeError) as e:
        print("  鉅亨網搜尋失敗", q, e)
    return out


def pick_news(items: list, must: str, n: int = 3) -> list:
    seen, res = set(), []
    for x in sorted(items, key=lambda x: (-(len(re.findall(HOT, x["t"])) + (3 if must and must in x["t"] else 0)), -x["ts"])):
        k = re.sub(r"\W", "", x["t"])[:16]
        listy = x["t"].count("、") >= 3 or "⊕" in x["t"]  # 一次點名很多檔的盤勢評論，不算這家公司的新聞
        if k in seen or listy or (must and must not in x["t"]):
            continue
        seen.add(k)
        res.append([x["id"], x["t"], x["s"], x["ts"]])
        if len(res) >= n:
            break
    return res


def kline(name: str) -> dict | None:
    try:
        r = requests.get(f"https://raw.githubusercontent.com/loveage520-prog/tw-stock-board/kline/k/{name}.json", timeout=20)
        return r.json() if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def reaction(k: dict | None, d: str, same_day: bool) -> list | None:
    """消息後第一個交易日的漲跌幅：[日期, 漲跌%]。same_day＝消息在開盤前（美股盤前財報）"""
    if not k:
        return None
    ds, cs = k.get("d") or [], k.get("c_") or []
    for i, x in enumerate(ds):
        if (x >= d if same_day else x > d) and i > 0 and cs[i - 1]:
            return [x, round((cs[i] / cs[i - 1] - 1) * 100, 2)]
    return None


def pdf_lines(url: str, limit: int = 45) -> list:
    """從法說簡報 PDF 擷取幾句原文；放在子程序跑，超過 limit 秒就放棄（避免單一壞檔卡住整個盤後排程）"""
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    pr = ctx.Process(target=_pdf_child, args=(url, q), daemon=True)
    pr.start()
    pr.join(limit)
    if pr.is_alive():
        pr.terminate()
        pr.join(5)
        print("  簡報讀取逾時，略過", url[-24:])
        return []
    try:
        return q.get(timeout=2)
    except Exception:  # noqa: BLE001
        return []


def _pdf_child(url: str, q) -> None:
    q.put(_pdf_lines(url))


def _pdf_lines(url: str) -> list:
    """從法說簡報 PDF 擷取幾句有關鍵字、有數字的原文（程式擷取，不是改寫）"""
    try:
        from io import BytesIO
        from pypdf import PdfReader
        r = requests.get(url, headers=UA, timeout=25)
        if r.status_code != 200 or not r.content.startswith(b"%PDF") or len(r.content) > 20e6:
            return []
        pages = PdfReader(BytesIO(r.content)).pages
        lines = []
        for pg in pages[:30]:
            for ln in (pg.extract_text() or "").splitlines():
                ln = re.sub(r"\s+", " ", re.sub(r"[\ue000-\uf8ff\u25a0-\u25ff\u2580-\u259f]", " ", re.sub(r"[\u2f00-\u2fdf\uf900-\ufaff]", lambda m: unicodedata.normalize("NFKC", m.group()), ln))).strip(" •●■◆◼▪-–·")
                if good_line(ln):
                    lines.append(ln)
        seen, out = set(), []
        for ln in sorted(lines, key=lambda x: -len(re.findall(KEY, x, re.I))):
            k = re.sub(r"\W", "", ln)[:12]
            if k not in seen:
                seen.add(k)
                out.append(ln)
            if len(out) >= 4:
                break
        return out
    except Exception as e:  # noqa: BLE001
        print("  簡報讀取失敗", url[-24:], e)
        return []


def good_line(ln: str) -> bool:
    """像一句話的才要：有關鍵字、有數字、中文夠多，不是表格欄位或頁尾"""
    if not (14 <= len(ln) <= 80) or not re.search(KEY, ln, re.I) or not re.search(r"\d", ln):
        return False
    if re.search(r"©|Copyright|免責|Disclaimer|www\.|http|註[:：]|資料來源", ln, re.I):
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", ln))
    nums = re.findall(r"(?<![\w.])[-+(]?\d[\d,.%)]*(?![\w])", ln)
    if cjk < 8 or len(nums) >= 4 and cjk < 14:  # 表格列：一串數字、中文很少
        return False
    toks = ln.split(" ")
    if len(toks) >= 5 and sum(map(len, toks)) / len(toks) <= 6:  # 很多短欄位用空白隔開＝表格標題
        return False
    return not re.search(r"(\d[\d,.%]*\s+){3,}", ln)


def tw_recap(conf: list, amt: dict, chain_tw: set, now: datetime) -> list:
    """最近 7 天已開完的重要法說：新聞重點、簡報摘錄、隔日股價反應"""
    done = []
    for x in conf:
        try:
            t = datetime.strptime(x["d"] + " " + (x["time"] or "09:00")[:5], "%Y-%m-%d %H:%M").replace(tzinfo=TPE)
        except ValueError:
            t = datetime.strptime(x["d"], "%Y-%m-%d").replace(tzinfo=TPE)
        if t + timedelta(hours=2) <= now and (now - t).days < 7:
            done.append({**x, "_t": t})
    done = [x for x in done if (x.get("a") or 0) >= 2 or x["c"] in chain_tw]
    done.sort(key=lambda x: -(x.get("a") or 0))
    out = []
    for x in done[:12]:
        nm = re.sub(r"-KY|\*|-創", "", x["n"])
        t0 = x["_t"].timestamp() - 3 * 3600
        items = cnyes_search(f"{nm} 法說", t0, t0 + 5 * 86400) + cnyes_search(nm, t0, t0 + 5 * 86400)
        news = pick_news(items, nm)
        hl = pdf_lines(x["pdf"]) if x.get("pdf") else []
        k = kline(x["c"])
        rx = reaction(k, x["d"], same_day=x["_t"].hour < 9)
        out.append({"c": x["c"], "n": x["n"], "d": x["d"], "time": x["time"], "sum": x["sum"], "pdf": x.get("pdf", ""), "a": x.get("a"),
                    "news": news, "hl": hl, "rx": rx, "m": x["m"]})
        print(f"  法說後重點 {x['n']}：新聞 {len(news)}、簡報摘錄 {len(hl)}", flush=True)
        time.sleep(0.8)
    return out


def us_recap(earn: list, today: date) -> list:
    """最近 7 天已公布的美股財報：實際 EPS、優於／低於預期、隔天股價反應、新聞重點"""
    out = []
    for e in earn:
        if e.get("act") is None or "." in e["s"] or (today - date.fromisoformat(e["d"])).days > 7:
            continue
        name = e.get("zh") or e["s"]
        t0 = datetime.fromisoformat(e["d"]).replace(tzinfo=TPE).timestamp() - 86400
        news = pick_news(cnyes_search(f"{name} 財報", t0, t0 + 5 * 86400), name)
        rx = reaction(kline("us_" + e["s"].replace("^", "_").replace("/", "-")), e["d"], same_day=e.get("tk") == "time-pre-market")
        out.append({**e, "news": news, "rx": rx})
        time.sleep(0.8)
    return sorted(out, key=lambda e: (-(1 if (e.get("rel") or {}).get("tw") else 0), -(e["cap"] or 0)))


def roc(d: date) -> str:
    return f"{d.year - 1911}/{d.month:02d}/{d.day:02d}"


def mops_conf(months: set) -> list:
    out = []
    for y, m in sorted(months):
        for typ, mk in (("sii", "上市"), ("otc", "上櫃")):
            try:
                r = S.post("https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1", timeout=40,
                           data={"encodeURIComponent": "1", "step": "1", "firstin": "1", "off": "1", "TYPEK": typ,
                                 "year": str(y - 1911), "month": f"{m:02d}", "co_id": ""})
                r.encoding = "utf-8"
            except Exception as e:  # noqa: BLE001
                print("  法說會查詢失敗", typ, y, m, e)
                continue
            for row in re.findall(r"<tr[^>]*class='(?:even|odd)'[^>]*>(.*?)</tr>", r.text, re.S):
                tds = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip() for t in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
                if len(tds) < 6:
                    continue
                video = re.findall(r"https?://[^\s'\"<]+\.(?:mp4)|https?://(?:youtu\.be|www\.youtube\.com)/[^\s'\"<]+", row)
                site = re.findall(r"href='(https?://[^']+)'", row)
                pdf = re.findall(r'fileName\.value="([\w.-]+?M\d*\.pdf)"', row, re.I)
                out.append({"c": tds[0], "n": tds[1], "roc": tds[2], "time": tds[3], "where": tds[4][:60], "sum": tds[5][:220], "m": mk,
                            "video": video[0] if video else "", "site": site[0] if site else "",
                            "pdf": PDF_URL + pdf[0] if pdf else ""})
            time.sleep(1.5)
    return out


def finite(o):
    """把資料裡的 NaN／Infinity 換成 None。"""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: finite(v) for k, v in o.items()}
    if isinstance(o, list):
        return [finite(v) for v in o]
    return o


def tw_context() -> tuple[dict, dict, dict]:
    """最新月營收年增率、本益比位階、今日成交值（排序用）"""
    rev = {}
    for f in sorted((BASE / "pulse_data" / "extra").glob("mops_*_*.json")):
        ym = f.stem.split("_")[-1]
        try:
            for c, v in json.loads(f.read_text("utf-8")).items():
                if isinstance(v[5], (int, float)) and math.isfinite(v[5]):
                    rev[c] = [f"{ym[:4]}/{ym[4:]}", v[5]]
        except (ValueError, OSError, IndexError):
            pass
    pe = {}
    try:
        pe = json.loads((BASE / "pulse_data" / "pe" / "web.json").read_text("utf-8"))["s"]
    except (OSError, ValueError, KeyError):
        pass
    amt = {}
    try:
        for r in json.loads((BASE / "pulse_data" / "board" / "live.json").read_text("utf-8"))["r"]:
            amt[r[0]] = r[10]
    except (OSError, ValueError, KeyError):
        pass
    return rev, pe, amt


def dividends(days: list) -> list:
    want = {roc(d).replace("/", "年", 1).replace("/", "月") + "日": d for d in days}  # 115年12月22日
    r = get("https://www.twse.com.tw/rwd/zh/exRight/TWT48U?response=json")
    out = []
    try:
        js = r.json() if r else {}
        for x in js.get("data", []):
            d = want.get(x[0])
            c = str(x[1]).strip()
            if not d or not re.fullmatch(r"\d{4}", c):
                continue  # 只列一般股票（ETF 另外很多，略過）
            cash = money(re.sub("<[^>]+>", "", str(x[7])))
            out.append({"d": str(d), "c": c, "n": str(x[2]).strip(), "k": x[3], "cash": cash, "stock": money(x[4])})
    except (ValueError, IndexError, TypeError) as e:
        print("  除權息解析失敗", e)
    return out


def tw_holidays(years: set) -> dict:
    out = {}
    for y in years:
        r = get(f"https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json&date={y}0101")
        try:
            for x in (r.json().get("data") or []) if r else []:
                if "無交易" in x[1] or "放假" in (x[2] or "") or "休市" in x[1]:
                    out[x[0]] = x[1].split("，")[0][:20]
        except (ValueError, IndexError):
            pass
    return out


def third_wed(y: int, m: int) -> date:
    d = date(y, m, 15)
    return d + timedelta(days=(2 - d.weekday()) % 7)


def main():
    import faulthandler
    faulthandler.dump_traceback_later(540, exit=True)  # 9 分鐘還沒跑完：印出卡在哪裡並結束
    OUT.mkdir(parents=True, exist_ok=True)
    today = datetime.now(TPE).date()
    W = weeks(today)
    days = W["this"] + W["next"]
    past = [today - timedelta(days=i) for i in range(7, -1, -1) if (today - timedelta(days=i)).weekday() < 5]
    alld = sorted(set(days) | set(past))
    rel, zh = us_chain()
    rev, pe, amt = tw_context()
    ec, ea = [], []
    try:  # 上一次的結果：某天抓不到時沿用
        old = json.loads((OUT / "week.json").read_text("utf-8"))
    except (OSError, ValueError):
        old = {}
    old_ea = old.get("earn", []) + [e for e in (old.get("recap") or {}).get("us", [])]
    keep = lambda lst, d: [{k: v for k, v in e.items() if k not in ("news", "rx")} for e in lst if e.get("d") == str(d)]  # noqa: E731
    ea_past, miss = [], 0
    for d in alld:
        x = earnings(d, rel, zh)
        if x is None:
            miss += 1
            x = list({e["s"]: e for e in keep(old_ea, d)}.values())
        if d in days:
            ea += x
            y = econ(d)
            if y is None:
                miss += 1
                y = keep(old.get("econ", []), d)
            ec += y
        else:
            ea_past += x
        time.sleep(0.6)
    if miss:
        print(f"  那斯達克有 {miss} 次沒抓到，沿用上一次的資料", flush=True)
    print("數據、財報完成", flush=True)
    conf = mops_conf({(d.year, d.month) for d in alld})
    print("法說會清單", len(conf), flush=True)
    rocs = {roc(d): str(d) for d in alld}
    dayset = {str(d) for d in days}
    tw_conf = []
    for x in conf:
        d = rocs.get(x["roc"])
        if not d:
            continue
        p = pe.get(x["c"]) or []
        tw_conf.append({**x, "d": d, "rev": rev.get(x["c"]), "pe": p[0] if p else None, "pos": p[3] if len(p) > 3 else None,
                        "a": amt.get(x["c"], 0)})
    tw_conf.sort(key=lambda x: (x["d"], -(x["a"] or 0)))
    chain_tw = {t[0] for v in rel.values() for t in v.get("tw", [])}
    recap = {"tw": tw_recap(tw_conf, amt, chain_tw, datetime.now(TPE)), "us": us_recap(ea + ea_past, today)}
    tw_conf = [x for x in tw_conf if x["d"] in dayset]
    divs = dividends(days)
    for x in divs:
        x["a"] = amt.get(x["c"], 0)
    hol_tw = tw_holidays({d.year for d in days})
    notes = []
    for d in days:
        k = str(d)
        if k in hol_tw:
            notes.append({"d": k, "m": "台股", "t": "休市：" + hol_tw[k], "lv": 3})
        if k in US_HOLIDAYS:
            notes.append({"d": k, "m": "美股", "t": "休市：" + US_HOLIDAYS[k], "lv": 3})
        if k in US_HALF:
            notes.append({"d": k, "m": "美股", "t": US_HALF[k], "lv": 2})
        if d == third_wed(d.year, d.month):
            notes.append({"d": k, "m": "台股", "t": "台指期、台指選擇權月結算（結算前後波動常放大）", "lv": 2})
        elif d.weekday() == 2:
            notes.append({"d": k, "m": "台股", "t": "台指週選擇權結算", "lv": 1})
    res = {"t": f"{datetime.now(TPE):%Y-%m-%d %H:%M}", "weeks": {k: [str(d) for d in v] for k, v in W.items()},
           "econ": ec, "earn": ea, "conf": tw_conf, "recap": recap, "div": divs, "notes": notes}
    res = finite(res)  # NaN／Infinity 不是合法 JSON，瀏覽器會整包讀不進來
    (OUT / "week.json").write_text(json.dumps(res, allow_nan=False, ensure_ascii=False, separators=(",", ":")), "utf-8")
    nx = set(res["weeks"]["next"])
    print(f"下周大事：數據 {sum(e['d'] in nx for e in ec)}、美股財報 {sum(e['d'] in nx for e in ea)}、台股法說 {sum(e['d'] in nx for e in tw_conf)}、"
          f"除權息 {sum(e['d'] in nx for e in divs)}、提醒 {sum(e['d'] in nx for e in notes)}；"
          f"法說後重點 {len(recap['tw'])}、美股財報結果 {len(recap['us'])}")


if __name__ == "__main__":
    main()
