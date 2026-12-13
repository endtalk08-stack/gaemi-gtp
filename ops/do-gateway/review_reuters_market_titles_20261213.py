"""One-off title audit; one list call, no detail, no AI, no production writes."""
import sys,json,re,html,urllib.request,urllib.parse,urllib.error,datetime as dt,collections,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
BASE="https://api.tradingviewapi.com/api/news"
KEY=api_key()
KST=dt.timezone(dt.timedelta(hours=9))
NOW=dt.datetime.now(KST)
def log(k,v):
    print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def get(path=""):
    req=urllib.request.Request(BASE+path,headers={"Authorization":"Bearer "+KEY,"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=12) as r:
        return json.load(r)
# Provisional title-only filter, no AI calls for classification.
rules=[
("지수",r"\b(?:wall st(?:reet)?|nasdaq|s&p\s*500|dow jones|dow industrials|u\.?s\.? (?:stock|equity|share|index)(?:s| futures)?|global (?:stocks|equities)|stock index futures)\b"),
("원자재",r"\b(?:crude|oil prices?|brent|wti|gold|silver|opec|copper|oil supply|oil demand|oil inventories|oil production|oil rig|natural gas)\b"),
("금리",r"\b(?:fed|federal reserve|ecb|bank of japan|interest rates?|rate (?:cuts?|hikes?)|treasur(?:y|ies)|bond yields?|central banks?)\b"),
("지표",r"\b(?:inflation|cpi|pce|gdp|payrolls?|jobless claims|retail sales|pmi|unemployment|consumer confidence|economic growth)\b"),
("정책",r"\b(?:tariffs?|trade deal|trade talks|sanctions?|export controls?|fiscal policy|government shutdown|trade policy)\b"),
("국제",r"\b(?:u\.?s\.? dollar|dollar index|forex|yen|euro|global markets|world stocks|geopolitical|ceasefire|peace talks)\b")]
def category(title):
    if re.search(r"\b(?:bitcoin|btc|crypto(?:currency)?|ether(?:eum)?)\b",title,re.I):return None
    return next((name for name,p in rules if re.search(p,title,re.I)),None)
def main():
    d=get("?"+urllib.parse.urlencode({"lang":"en","provider":"reuters","paginate":"true","limit":200})).get("data") or {}
    rows=d.get("items") or []
    seen={}
    for r in rows:
        if str((r.get("provider") or {}).get("id","")).lower()=="reuters" and r.get("id") and isinstance(r.get("published"),(int,float)):
            seen[str(r["id"])]=r
    items=sorted(seen.values(),key=lambda r:r["published"],reverse=True)
    for i,r in enumerate(items,1):
        title=str(r.get("title") or "").strip()
        date=dt.datetime.fromtimestamp(r["published"],KST).strftime("%m-%d %H:%M")
        log("TITLE",[i,date,category(title) or "-",title])
    log("AUDIT",{"count":len(items),"total_available":d.get("total_available"),"has_more":d.get("has_more"),"list_calls":1,"detail_calls":0,"ai_calls":0,"production_write":"NONE","now":NOW.isoformat()})
if __name__=="__main__":main()
