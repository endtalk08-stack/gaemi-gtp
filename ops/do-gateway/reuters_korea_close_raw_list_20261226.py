"""Read only Korean Reuters raw API lists. No AI, no production changes."""
import sys, json, datetime as dt, re
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
KST=dt.timezone(dt.timedelta(hours=9))
for name,extra in [("all",{}),("KR",{"market_country":"KR"})]:
    try:
        data=tv("",{"provider":"reuters","lang":"ko","paginate":"true","limit":200,**extra})
        rows=data.get("items",[])
        hits=[]
        close=[]
        dates=[]
        for r in rows:
            if (r.get("provider") or {}).get("id")!="reuters":continue
            title=str(r.get("title") or "")
            syms=[str(x.get("symbol") or "") for x in r.get("relatedSymbols",[]) if isinstance(x,dict)]
            ts=dt.datetime.fromtimestamp(r["published"],KST).isoformat() if isinstance(r.get("published"),(int,float)) else ""
            dates.append(ts)
            is_korea=bool(re.search(r"코스피|코스닥|한국 증시|한국 주식|서울 증시|국내 증시|유가증권시장|한국 시장|KOSPI|KOSDAQ|South Korea|Korean stocks",title,re.I)) or any(s.startswith("KRX:") for s in syms)
            is_close=bool(re.search(r"마감|거래 종료|장 종료|장 마쳐|종가|closing|close|end(?:s|ed)?\s+higher|end(?:s|ed)?\s+lower",title,re.I))
            if is_korea or name=="KR":
                row={"title":title,"time":ts,"symbols":syms[:12],"id":r.get("id")}
                hits.append(row)
                if is_close:close.append(row)
        print("KR_REUTERS_LIST="+json.dumps({"scope":name,"count":len(rows),"earliest":min(dates,default=None),"latest":max(dates,default=None),"korea_hits":hits,"close_matches":close},ensure_ascii=False),flush=True)
    except Exception as e:
        print("KR_REUTERS_ERROR="+name+":"+type(e).__name__,flush=True)
