import requests, json, datetime as dt
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36","Accept":"application/json, text/plain, */*"}
def show(n,u,k=500,**kw):
    try:
        r=requests.get(u,headers=UA,timeout=25,**kw) if 'data' not in kw else requests.post(u,headers=UA,timeout=25,**kw)
        print("==",n,r.status_code,len(r.content)); print(r.text[:k].replace("\n"," ")); return r
    except Exception as e: print("==",n,"ERR",e)
show("ff next","https://nfs.faireconomy.media/ff_calendar_nextweek.json",700)
show("ff this","https://nfs.faireconomy.media/ff_calendar_thisweek.json",300)
show("nasdaq earn","https://api.nasdaq.com/api/calendar/earnings?date=2026-12-22",900)
show("twse holiday","https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json",400)
show("twse exright","https://www.twse.com.tw/rwd/zh/exRight/TWT48U?response=json",700)
show("tpex exright","https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?response=json",400)
for typ in ("sii","otc"):
    r=show("mops 法說 "+typ,"https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1",1500,data={"encodeURIComponent":"1","step":"1","firstin":"1","off":"1","TYPEK":typ,"year":"115","month":"12","co_id":""})
show("mops new api","https://mops.twse.com.tw/mops/api/t100sb02_1",400,data=json.dumps({"companyId":"","marketKind":"sii","year":"115","month":"12"}))
show("cnyes cal","https://api.cnyes.com/media/api/v1/calendar/events?startAt=1766332800&endAt=1766764800",500)
