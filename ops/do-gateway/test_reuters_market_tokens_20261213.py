"""One-off Reuters list and 3-article token test; no production writes."""
import sys,json,re,html,urllib.request,urllib.parse,urllib.error,datetime as dt,collections,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
from backend.us_bitcoin_own_news import ask_groq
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
def clean(s):
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s))).strip()
def text_of(v):
    if isinstance(v,str):return clean(v)
    if isinstance(v,list):return " ".join(t for x in v if (t:=text_of(x)))
    if isinstance(v,dict):
        return " ".join(t for k in ("text","children","paragraphs","content","body","value","description","data","params") if k in v and (t:=text_of(v[k])))
    return ""
def body_of(d):
    if not isinstance(d,dict):return ""
    opts=[]
    for k,v in d.items():
        if k.lower() in ("body","content","text","articlebody","article_body","text_ast","astdescription","shortdescription","description","summary","paragraphs","story","article","data"):
            if isinstance(v,dict) and k.lower() in ("story","article","data"):
                opts.append(body_of(v))
            else:opts.append(text_of(v))
    return max(opts,key=len,default="")
def main():
    d=get("?"+urllib.parse.urlencode({"lang":"en","provider":"reuters","paginate":"true","limit":200})).get("data") or {}
    rows=d.get("items") or []
    seen={}
    for r in rows:
        if str((r.get("provider") or {}).get("id","")).lower()!="reuters" or not r.get("id") or not isinstance(r.get("published"),(int,float)):continue
        seen[str(r["id"])]=r
    reuters=sorted(seen.values(),key=lambda r:r["published"],reverse=True)
    candidates=[]
    dates=collections.defaultdict(lambda:{"reuters":0,"selected":0})
    for r in reuters:
        date=dt.datetime.fromtimestamp(r["published"],KST).date().isoformat()
        dates[date]["reuters"]+=1
        cat=category(str(r.get("title") or ""))
        if cat:
            dates[date]["selected"]+=1
            candidates.append((r,cat))
    recent=lambda r: NOW.timestamp()-86400<=r["published"]<=NOW.timestamp()+300
    log("REUTERS_LIST",{"list_requests":1,"all":len(rows),"reuters":len(reuters),"selected":len(candidates),"total_available":d.get("total_available"),"has_more":d.get("has_more"),"last24h_reuters":sum(recent(r) for r in reuters),"last24h_selected":sum(recent(r) for r,c in candidates),"dates":dict(dates),"category_counts":dict(collections.Counter(c for r,c in candidates)),"sample":[{"title":r.get("title"),"category":c,"date":dt.datetime.fromtimestamp(r["published"],KST).isoformat()} for r,c in candidates[:12]]})
    # Choose three distinct categories if possible; older candidates may be sampled for token measurement.
    chosen=[]; cats=set(); titles=set()
    # Prefer actual market-wide stories, rather than individual-company headlines.
    candidates.sort(key=lambda rc: (not bool(re.search(r"\b(?:US Senate passes stopgap|US stocks end|Dollar heads|Nasdaq, S&P 500 end)\b",str(rc[0].get("title","")),re.I)), -rc[0]["published"]))
    for distinct in (True,False):
        for r,c in candidates:
            title=str(r.get("title") or "")
            if r["id"] in {x["id"] for x,y in chosen} or title.lower() in titles or (distinct and c in cats):continue
            chosen.append((r,c));cats.add(c);titles.add(title.lower())
            if len(chosen)==3:break
        if len(chosen)==3:break
    details=ai_calls=0
    for r,c in chosen:
        details+=1
        info={"title":r.get("title"),"category":c,"permission":r.get("permission"),"date":dt.datetime.fromtimestamp(r["published"],KST).isoformat()}
        try:
            raw=get("/"+urllib.parse.quote(str(r["id"]),safe=""))
            data=raw.get("data") or {}
            body=body_of(data)
            info.update(detail_keys=list(data) if isinstance(data,dict) else [],body_chars=len(body),ast_chars=len(text_of(data.get("astDescription"))),short_chars=len(text_of(data.get("shortDescription"))))
            # Never substitute a headline for an unavailable article.
            if not body or len(body)<100 or body==clean(str(r.get("title",""))):
                log("REUTERS_DETAIL_UNAVAILABLE",info);continue
            ai_calls+=1
            output,usage=ask_groq([{"title":r.get("title",""),"body":body}])
            info.update(usage=usage,output=output)
            log("REUTERS_TOKEN",info)
        except urllib.error.HTTPError as e:
            log("REUTERS_HTTP",{**info,"status":e.code})
        except Exception as e:
            log("REUTERS_ERROR",{**info,"error":type(e).__name__})
    log("REUTERS_DONE",{"list_calls":1,"detail_calls":details,"ai_calls":ai_calls,"production_write":"NONE"})
if __name__=="__main__":main()
