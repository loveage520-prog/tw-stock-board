import json, re, requests, html
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
def show(name,url,n=1500,**kw):
    try:
        r=requests.get(url,headers=UA,timeout=25,**kw); print("==",name,r.status_code); print(r.text[:n])
    except Exception as e: print("==",name,"ERR",e)
show("cnyes symbolNews","https://api.cnyes.com/media/api/v1/newslist/TWS:2330:STOCK/symbolNews?limit=5",1200)
show("cnyes search","https://ess.api.cnyes.com/ess/api/v1/news/keyword?q=%E6%B3%95%E8%AA%AA&limit=5&page=1",1500)
show("cnyes search2","https://api.cnyes.com/media/api/v1/search?q=%E6%B3%95%E8%AA%AA&limit=5",800)
r=requests.get("https://api.nasdaq.com/api/calendar/earnings?date=2026-12-17",headers=UA,timeout=25); rows=r.json()["data"]["rows"]
print("== nasdaq past", [x for x in rows if x["symbol"] in ("MU","NKE","ACN")])
S=requests.Session(); S.headers.update(UA)
r=S.post("https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1",data={"encodeURIComponent":"1","step":"1","firstin":"1","off":"1","TYPEK":"sii","year":"115","month":"12","co_id":""},timeout=40); r.encoding="utf-8"
rows=re.findall(r"<tr[^>]*class='(?:even|odd)'[^>]*>(.*?)</tr>", r.text, re.S)
print("== mops rows",len(rows)); print(r.text[:1500]); print(rows[0][:3000] if rows else "")
for row in rows:
    if "pdf" in row.lower(): print("== pdf row", row[:2500]); break
