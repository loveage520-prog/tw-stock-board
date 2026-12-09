import yfinance as yf, datetime as dt, requests
print("yfinance", yf.__version__, "UTC now", dt.datetime.utcnow())
for t in ["TSM","NVDA","SPY","QQQ","AAPL"]:
    try:
        d = yf.download(t, period="2d", interval="5m", prepost=True, progress=False, auto_adjust=False)
        idx = d.index.tz_convert("America/New_York")
        print(t, "bars", len(d), "last", idx[-1], float(d["Close"].iloc[-1].iloc[0] if hasattr(d["Close"].iloc[-1],'iloc') else d["Close"].iloc[-1]))
        late = [str(i) for i in idx if i.hour >= 20 or i.hour < 4]
        print("  overnight bars:", len(late), late[-3:])
    except Exception as e: print(t, "ERR", e)
    try:
        fi = yf.Ticker(t).fast_info; print("  fast last", fi.get("lastPrice"))
    except Exception as e: print("  fast ERR", e)
UA={"User-Agent":"Mozilla/5.0"}
for t in ["TSM","NVDA"]:
    try:
        r=requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1m&range=1d&includePrePost=true",headers=UA,timeout=20).json()
        m=r["chart"]["result"][0]["meta"]; print(t,"meta",{k:m.get(k) for k in ("regularMarketPrice","regularMarketTime","currentTradingPeriod","hasPrePostMarketData")})
        ts=r["chart"]["result"][0]["timestamp"]; print("  last ts", dt.datetime.utcfromtimestamp(ts[-1]))
    except Exception as e: print(t,"chart ERR",e)
    try:
        q=requests.get(f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={t}",headers=UA,timeout=20)
        print("  v7", q.status_code, q.text[:300])
    except Exception as e: print("  v7 ERR", e)
