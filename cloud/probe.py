import requests, re, json
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept":"application/json, text/plain, */*"}
r=requests.get("https://api.nasdaq.com/api/calendar/economicevents?date=2026-12-22",headers=UA,timeout=25); print("== econ",r.status_code); print(r.text[:1500])
r=requests.post("https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1",headers=UA,timeout=30,data={"encodeURIComponent":"1","step":"1","firstin":"1","off":"1","TYPEK":"sii","year":"115","month":"12","co_id":""})
r.encoding="utf-8"; h=r.text
i=h.find("公司代號"); print("== mops head"); print(re.sub(r"\s+"," ",h[i-300:i+2500]))
rows=re.findall(r"<tr[^>]*class='(?:even|odd)'[^>]*>(.*?)</tr>",h,re.S); print("rows",len(rows))
for x in rows[:3]: print("ROW", re.sub(r"\s+"," ",re.sub("<[^>]+>","|",x))[:600])
