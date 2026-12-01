import json, requests, time
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
def show(name, url, n=600, **kw):
    try:
        r = requests.get(url, headers=UA, timeout=25, **kw)
        print("==", name, r.status_code, len(r.content)); print(r.text[:n].replace("\n", " ")); return r
    except Exception as e:
        print("==", name, "ERR", e)
show("twse pe now", "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=20261130&selectType=ALL&response=json")
time.sleep(3)
show("twse pe 2021", "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=20211203&selectType=ALL&response=json")
time.sleep(3)
show("twse pe 2017", "https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date=20171201&selectType=ALL&response=json", 400)
show("tpex pe new", "https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date=2021/12/03&response=json")
show("tpex pe new2", "https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date=2026/11/30&id=&response=json")
show("tpex pe old", "https://www.tpex.org.tw/web/stock/aftertrading/peratio_analysis/pera_result.php?l=zh-tw&o=json&d=110/12/03")
show("tpex openapi pe", "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis", 400)
r = show("cnyes list", "https://api.cnyes.com/media/api/v1/newslist/category/tw_stock?limit=2", 100)
try:
    for x in r.json()["items"]["data"][:2]:
        print({k: (v if k not in ("content",) else str(v)[:50]) for k, v in x.items()})
except Exception as e: print(e)
show("cnyes sym1", "https://api.cnyes.com/media/api/v1/newslist/TWS:2330:STOCK/symbolNews?limit=3", 800)
show("cnyes sym2", "https://ess.api.cnyes.com/ess/api/v1/news/keyword?q=%E5%8F%B0%E7%A9%8D%E9%9B%BB&limit=3&page=1", 800)
show("cnyes sym3", "https://api.cnyes.com/media/api/v1/search?q=2330&limit=3", 500)
show("twse openapi co", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L", 500)
show("tpex openapi co", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O", 500)
show("twse fmtqik", "https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=20261130&response=json", 400)
show("yahoo news", "https://tw.stock.yahoo.com/rss?s=2330.TW", 600)
s = requests.Session(); s.headers.update({**UA, "Referer": "https://mis.twse.com.tw/stock/index.jsp"})
s.get("https://mis.twse.com.tw/stock/index.jsp", timeout=10)
r = s.get("https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_2330.tw|tse_t00.tw&json=1&delay=0", timeout=15)
print("== mis", r.text[:1500])
