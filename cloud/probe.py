import json, requests
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
r=requests.get("https://api.cnyes.com/media/api/v1/newslist/TWS:2330:STOCK/symbolNews?limit=3",headers=UA,timeout=20).json()
for x in r["items"]["data"]: print({k:(v if k!="coverSrc" else "") for k,v in x.items()})
for u in ["https://mopsov.twse.com.tw/nas/STR/110920261217M002.pdf","https://doc.twse.com.tw/nas/STR/110920261217M002.pdf","https://mops.twse.com.tw/nas/STR/110920261217M002.pdf"]:
    try:
        x=requests.get(u,headers=UA,timeout=20); print("PDF",u,x.status_code,x.headers.get("content-type"),len(x.content),x.content[:8])
    except Exception as e: print("PDF",u,"ERR",e)
x=requests.post("https://mopsov.twse.com.tw/server-java/FileDownLoad",data={"step":"9","filePath":"/home/html/nas/STR/","fileName":"110920261217M002.pdf","functionName":"t100sb02_1"},headers=UA,timeout=30)
print("POST",x.status_code,x.headers.get("content-type"),len(x.content),x.content[:8])
r=requests.get("https://api.nasdaq.com/api/calendar/earnings?date=2026-12-16",headers=UA,timeout=25).json()
print("nasdaq 12/16",[x for x in r["data"]["rows"] if x["symbol"] in ("LEN","JBL")], list(r["data"].keys()))
r=requests.get("https://ess.api.cnyes.com/ess/api/v1/news/keyword?q=%E7%94%B2%E9%AA%A8%E6%96%87&limit=4&page=1",headers=UA,timeout=20).json()
for x in r["data"]["items"]: print("ORCL",x["title"],x.get("summary"),[c["name"] for c in x["category"]])
r=requests.get("https://ess.api.cnyes.com/ess/api/v1/news/keyword?q=%E5%A4%A7%E9%87%8F+%E6%B3%95%E8%AA%AA&limit=4&page=1",headers=UA,timeout=20).json()
for x in r["data"]["items"]: print("大量",x["title"],x.get("summary"),[c["name"] for c in x["category"]])
x=requests.get("https://raw.githubusercontent.com/loveage520-prog/tw-stock-board/kline/k/2330.json",timeout=20); print("kline",x.status_code,x.text[:400])
