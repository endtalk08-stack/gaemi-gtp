"""Reuters-only market news. Isolated state and R2 object, same AI as Bitcoin."""
from __future__ import annotations
import collections,datetime as dt,fcntl,hashlib,html,json,os,re,urllib.parse,urllib.request,urllib.error
from pathlib import Path
from backend.tv_news_collect import api_key
from backend.us_bitcoin_own_news import ask_groq,clean,date,read_state,write_state,build_item
BASE="https://api.tradingviewapi.com/api/news"
OBJECT_KEY="news/stocks/us/REUTERSOWN.json"
STATE_PATH=Path("/var/lib/gaemigtp-news/us-reuters-own-news-state.json")
KEEP=dt.timedelta(hours=24)
EVERY=dt.timedelta(minutes=5)
MAX_BODY_CHARS=6000
# Exclude company filings, personnel and crypto; match events, not isolated words.
EXCLUDE=r"\b(?:SEC filing|earnings preview|earnings summary|listing rule|inducement grants?|inducement award|board of directors|stock repurchase|share buyback|payroll (?:data|records)|cyber(?:security| security)? incident|bitcoin|btc|cryptocurrenc(?:y|ies)|crypto|ether(?:eum)?|Gold Reserve files|Barrick Gold.*underwriters)\b"
RULES=[
("정책",r"\b(?:government (?:shutdown|funding bill)|(?:senate|house).{0,40}(?:stopgap|funding bill)|funding bill.{0,60}copyright office|(?:US|U\.S\.|China|EU|Japan|UK).{0,65}(?:tariffs?|export licen[cs](?:e|es|ing)|export controls?|import restrictions?|trade (?:deal|talks|policy)|national security effects of imports|carbon market)|(?:EU ministers|Italy).{0,50}carbon market|Wall Street regulator.{0,60}disclosure rules)\b"),
("지수",r"\b(?:US stocks|U\.S\. stocks|Wall St(?:reet)?|Nasdaq|S&P ?500|Dow Jones|Dow industrials|global (?:stocks|equities)|stock index futures|investors seek balm in tech earnings).{0,95}\b(?:end|ends|bounce|bounces|rise|rises|fall|falls|gain|gains|drop|drops|higher|lower|rebound|rally|selloff|selling|week|dip-buyers|slump)\b|\bNasdaq.{0,160}(?:added to|to join|enter).{0,35}Nasdaq-100\b"),
("원자재",r"\b(?:gold|silver|crude|oil|Brent|WTI|copper|natural gas|LNG).{0,55}\b(?:prices?|rebounds?|rises?|falls?|drops?|gains?|slides?|surges?|supply|demand|inventories|production|fields|exports?|imports?)\b|\b(?:OPEC|EIA oil|oil fields|oil production|oil supply|oil demand|oil inventories)\b"),
("금리",r"\b(?:Fed|Federal Reserve|ECB|Bank of Japan|Bank of England|central bank).{0,90}\b(?:rate|rates|hike|hikes|cut|cuts|reserve management purchases|dot plot|inflation|monetary policy)\b|\b(?:Treasury yields|US bond yields|US Treasury bonds|US government bonds|interest rate decision)\b"),
("지표",r"\b(?:CPI|PCE|GDP|PMI|payrolls|jobless claims|retail sales|unemployment|consumer confidence|economic growth|inflation).{0,60}\b(?:rises?|falls?|grows?|slows?|accelerates?|beats?|misses?|forecast|estimates?|data|report|rate|increases?|decreases?)\b|\b(?:US|China|Japan|euro zone|UK|Germany).{0,35}\b(?:GDP|CPI|PMI|PCE|jobless claims|retail sales|unemployment rate|nonfarm payrolls)\b"),
("국제",r"\b(?:dollar|yen|euro|sterling|yuan|forex|FX).{0,65}\b(?:gain|gains|rise|rises|fall|falls|strengthens?|weakens?|slips?|rate outlook|higher|lower|weekly)\b|\b(?:Trump.{0,45}Xi|Xi.{0,45}Trump|G20 summit|(?:US|China|EU|Japan|UK).{0,50}(?:ceasefire|peace talks|trade talks)|Belg(?:ium|ian).{0,40}(?:government collapses|budget spat)|Moody.s.{0,40}Finland.{0,60}outlook)\b"),
]
# US-only: drop foreign market news (India, Japan, ...) before any detail request or AI call.
# "US"/"U.S." are matched case-sensitively so the word "us" does not count.
STRONG_US=r"(?:\bUS\b|\bU\.S\.|\b(?:United States|Wall St(?:reet)?|Washington|Trump|White House)\b)"
US_WORDS=r"\b(?:American|Fed|Federal Reserve|FOMC|Powell|Treasury|Treasuries|Nasdaq|S&P ?500|Dow(?: Jones)?|Congress|Senate)\b|(?<!Australian )(?<!Canadian )(?<!Zealand )(?<!Hong Kong )(?<!Singapore )(?<!Taiwan )\bdollar\b"
FOREIGN=r"\b(?:India|Indian|Japan|Japanese|Nikkei|China|Chinese|Hong Kong|Hang Seng|Korea|Korean|KOSPI|Taiwan|Australia|Australian|ASX|New Zealand|Canada|Canadian|TSX|Mexico|Mexican|Brazil|Brazilian|Argentina|Chile|Peru|Colombia|Venezuela|South Africa|South African|rand|rupee|Europe|European|euro zone|eurozone|ECB|Bank of England|Bank of Japan|BOJ|UK|Britain|British|FTSE|Germany|German|DAX|France|French|Italy|Italian|Spain|Spanish|Belgium|Belgian|Finland|Russia|Russian|Turkey|Egypt|Pakistan|Indonesia|Philippines|Vietnam|Thailand|Malaysia|Singapore|Saudi|OPEC|Asia|Asian|emerging market)\b"
def us_related(title):
    strong=bool(re.search(STRONG_US,title))
    if not strong and not re.search(US_WORDS,title,re.I):return False
    return strong or not re.search(FOREIGN,title,re.I)
def category(title):
    if re.search(EXCLUDE,title,re.I):return None
    if not us_related(title):return None
    if re.match(r"(?:US Treasury yields|US bond yields|Fed[\'’]s|NY Fed|Federal Reserve|ECB|Bank of Japan)\b",title,re.I) and re.search(r"\b(?:yield|yields|rate|rates|hike|hikes|cut|cuts|purchases|dot plot)\b",title,re.I):return "금리"
    if re.match(r"(?:Dollar|US dollar|Yen|Euro|Sterling|Yuan)\b",title,re.I) and re.search(r"\b(?:gain|gains|rise|rises|fall|falls|strengthens?|weakens?|slips?|rate outlook|higher|lower|weekly)\b",title,re.I):return "국제"
    return next((name for name,p in RULES if re.search(p,title,re.I)),None)
def event_key(title):
    t=clean(title).lower()
    for key,p in [
        ("us-stock-close",r"(?:us stocks end|nasdaq, s&p 500 end|wall st bounces|nasdaq is back).*(?:oil|tech|ai)"),
        ("us-funding",r"(?:senate passes.*(?:funding bill|stopgap bill)|funding bill.*copyright office|slows passage of us government funding bill)"),
        ("eu-carbon",r"(?:italy derails|eu ministers fail).*carbon market"),
        ("belgium-government",r"belgi(?:um|an).*government collapses"),
        ("quantum-export",r"us to (?:require|impose).*export licen"),
        ("fed-cook-hikes",r"fed.s cook.*(?:rate hikes|more hikes|more rate hikes)"),
        ("fed-waller-email",r"fed.s waller.*(?:email|rate demands)"),
        ("finland-rating",r"moody.s.*finland.*outlook"),
    ]:
        if re.search(p,t):return key
    return hashlib.sha256(re.sub(r"[^a-z0-9]+"," ",t).strip().encode()).hexdigest()[:24]
def markets_for(title,cat):
    result=[]
    for label,p in [("나스닥100",r"\b(?:Nasdaq|US stocks|Wall St)\b"),("S&P500",r"\b(?:S&P ?500|US stocks|Wall St)\b"),("미 국채",r"\b(?:Treasury yields|US bonds|Fed)\b"),("달러",r"\b(?:dollar|DXY)\b"),("WTI 유가",r"\b(?:WTI|crude|oil)\b"),("금",r"\bgold\b")]:
        if re.search(p,title,re.I):result.append(label)
    return result[:5]
def get(path):
    key=api_key()
    if not key:raise RuntimeError("tradingview_key_missing")
    req=urllib.request.Request(BASE+path,headers={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=12) as r:return json.load(r)
def fetch_list():
    data=get("?"+urllib.parse.urlencode({"lang":"en","provider":"reuters","paginate":"true","limit":200})).get("data") or {}
    if not isinstance(data.get("items"),list):raise ValueError("bad_list")
    return data["items"]
def text_of(v):
    if isinstance(v,str):return clean(v)
    if isinstance(v,list):return " ".join(t for x in v if (t:=text_of(x)))
    if isinstance(v,dict):return " ".join(t for k in ("text","children","paragraphs","content","body","value","description","data","params") if k in v and (t:=text_of(v[k])))
    return ""
def fetch_detail(nid):
    d=get("/"+urllib.parse.quote(nid,safe="")).get("data") or {}
    if not isinstance(d,dict):raise ValueError("bad_detail")
    return d
def select(rows,now):
    seen=set(); events=set(); out=[]
    for r in sorted((r for r in rows if isinstance(r,dict) and isinstance(r.get("published"),(int,float))),key=lambda r:r["published"],reverse=True):
        nid=str(r.get("id") or ""); title=clean(r.get("title")); cat=category(title)
        if not nid or not cat or str((r.get("provider") or {}).get("id","")).lower()!="reuters":continue
        published=dt.datetime.fromtimestamp(r["published"],dt.timezone.utc)
        if not now-KEEP<=published<=now+dt.timedelta(minutes=5):continue
        event=event_key(title)
        if nid in seen or event in events:continue
        seen.add(nid);events.add(event)
        out.append({"id":hashlib.sha256(("reuters:"+nid).encode()).hexdigest()[:16],"nid":nid,"title":title,"category":cat,"event":event,"published_at":published.isoformat(),"markets":markets_for(title,cat)})
    return out
def build(article,output,now):
    row=build_item({**article,"url":article["url"]},output,now)
    if row is None or not re.search(r"[가-힣]",row["keyword"]) or not all(re.search(r"[가-힣]",line) for line in output["lines"]):return None
    row.update(provider="Reuters",category=article["category"],article_format="reuters_two_sentence_summary",markets=article["markets"])
    return row
def upload(payload):
    from backend.us_macro_news import upload_json
    upload_json(payload,OBJECT_KEY)
def run(now=None,*,state_path=STATE_PATH,list_fetcher=fetch_list,detail_fetcher=fetch_detail,analyzer=ask_groq,uploader=upload):
    now=now or dt.datetime.now(dt.timezone.utc)
    state_path=Path(state_path)
    with open(str(state_path)+".lock","a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return {"status":"busy"}
        return _run(now,state_path,list_fetcher,detail_fetcher,analyzer,uploader)
def _run(now,path,list_fetcher,detail_fetcher,analyzer,uploader):
    state=read_state(path)
    last=date(state.get("last_checked"))
    if last and now-last<EVERY:return {"status":"not_due"}
    state["last_checked"]=now.isoformat()
    day=now.astimezone(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    if state.get("day")!=day:state.update(day=day,article_calls=0,tokens=0)
    prior=state["items"]
    state["items"]=[r for r in prior if (date(r.get("published_at")) or now-KEEP*2)>=now-KEEP]
    state["attempts"]={k:v for k,v in state["attempts"].items() if (date(v.get("at")) or now-KEEP*8)>=now-KEEP*7}
    state["events"]={k:v for k,v in state.get("events",{}).items() if (date(v) or now-KEEP*2)>=now-KEEP}
    state["dirty"]=bool(state.get("dirty") or len(prior)!=len(state["items"]))
    write_state(state,path)
    def flush():
        if state["dirty"]:
            uploader({"ok":True,"generated_at":now.isoformat(),"items":state["items"]})
            state["dirty"]=False;write_state(state,path)
    flush()
    if (date(state.get("backoff_until")) or now)<=now:pass
    else:return {"status":"backoff"}
    rows=select(list_fetcher(),now)
    pending=[r for r in rows if r["id"] not in state["attempts"] and r["event"] not in state["events"]]
    new=0;errors=[]
    for r in pending[:3]:
        # Reserve before detail and AI calls; failed requests never repeat automatically.
        state["article_calls"]+=1
        state["attempts"][r["id"]]={"at":now.isoformat(),"count":1}
        state["events"][r["event"]]=now.isoformat()
        write_state(state,path)
        try:
            d=detail_fetcher(r["nid"])
            body=text_of(d.get("astDescription"))
            if str(d.get("id") or "")!=r["nid"] or clean(d.get("title")).casefold()!=r["title"].casefold() or len(body)<100 or len(body)>MAX_BODY_CHARS:continue
            story=str(d.get("storyPath") or "")
            if not story.startswith("/news/") or story.startswith("//") or "\\" in story:continue
            r.update(body=body,url="https://www.tradingview.com"+story)
            # Conservative upper bound for input bytes + schema overhead + output cap.
            reserve=len(body.encode("utf-8"))+len(r["title"].encode("utf-8"))+2800
            state["tokens"]+=reserve;write_state(state,path)
            outputs,usage=analyzer([r])
            used=usage.get("total_tokens")
            if isinstance(used,int) and used>=0:state["tokens"]+=used-reserve
            matches=[x for x in outputs if isinstance(x,dict) and x.get("id")==1]
            item=build(r,matches[0],dt.datetime.now(dt.timezone.utc)) if len(matches)==1 else None
            if item:
                state["items"].append(item);state["dirty"]=True;new+=1
            write_state(state,path)
        except urllib.error.HTTPError as e:
            errors.append("HTTP_"+str(e.code))
            if e.code==429:
                state["backoff_until"]=(now+dt.timedelta(hours=24)).isoformat()
                write_state(state,path);break
        except Exception as e:errors.append(type(e).__name__)
    state["items"].sort(key=lambda r:r["published_at"],reverse=True)
    flush()
    return {"status":"published" if new else "no_new","new":new,"candidates":len(rows),"article_calls_today":state["article_calls"],"tokens_today":state["tokens"],"errors":errors}
if __name__=="__main__":
    print("[reuters-own-news] "+json.dumps(run(),ensure_ascii=False),flush=True)
