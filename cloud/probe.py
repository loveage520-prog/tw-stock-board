import requests, json, datetime as dt
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept":"application/json"}
print("UTC", dt.datetime.utcnow())
for t in ["TSM","NVDA","QQQ"]:
    for u in [f"https://api.nasdaq.com/api/quote/{t}/info?assetclass={'etf' if t=='QQQ' else 'stocks'}",
              f"https://api.nasdaq.com/api/quote/{t}/chart?assetclass={'etf' if t=='QQQ' else 'stocks'}&charttype=rs"]:
        try:
            r=requests.get(u,headers=UA,timeout=20); print(t,u.split('/')[-1][:30],r.status_code)
            d=r.json().get("data") or {}
            if "primaryData" in d: print("  ", json.dumps({k:d.get(k) for k in ("marketStatus","primaryData","secondaryData")},ensure_ascii=False)[:600])
            elif "chart" in d: c=d.get("chart") or []; print("   chart pts",len(c), c[-1] if c else None, d.get("timeAsOf"))
        except Exception as e: print(t,"ERR",e)
