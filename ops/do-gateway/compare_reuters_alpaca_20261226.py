"""Read-only list comparison: identical fixed 52-stock scope and rolling 24 hours.
No full-body requests, AI, news publication, DB writes, or recurring jobs."""
import datetime as dt,json,sys,os,urllib.parse,urllib.request,time,collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
from backend.us_stock_news_scope import TRADINGVIEW_NEWS_SYMBOLS,ALPACA_NEWS_SYMBOLS,canonical_news_symbol
KST=dt.timezone(dt.timedelta(hours=9)); now=dt.datetime.now(dt.timezone.utc); start=now-dt.timedelta(hours=24)
tv_symbols=list(TRADINGVIEW_NEWS_SYMBOLS); alpaca_symbols=list(ALPACA_NEWS_SYMBOLS)
assert len(tv_symbols)==len(alpaca_symbols)==52
scope={canonical_news_symbol(s) for s in alpaca_symbols}
def emit(label,obj):print(label+"="+json.dumps(obj,ensure_ascii=False),flush=True)
def canonical(s):return canonical_news_symbol(str(s).split(":")[-1])
def get(url,p,h):
    req=urllib.request.Request(url+"?"+urllib.parse.urlencode(p),headers=h)
    with urllib.request.urlopen(req,timeout=25) as r:return json.load(r)
def row(ident,title,when,symbols,provider):
    return {"id":str(ident),"title":title,"time":when.astimezone(KST).isoformat(),"symbols":sorted(symbols),"provider":provider}
def report(label,rows,meta):
    counts=collections.Counter(s for r in rows for s in r["symbols"])
    emit(label+"_COUNT",{"unique_articles":len(rows),"stocks_with_news":len(counts),"per_stock":dict(counts),**meta})
    emit(label+"_LIST",rows)
emit("WINDOW",{"start":start.astimezone(KST).isoformat(),"end":now.astimezone(KST).isoformat(),"scope":tv_symbols})
# One combined filtered Reuters news-list request, no article detail.
data=get("https://api.tradingviewapi.com/api/news",{"provider":"reuters","symbol":",".join(tv_symbols),"lang":"en","paginate":"true","limit":200,"offset":0},{"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"}).get("data") or {}
raw=data.get("items")
if not isinstance(raw,list):raise RuntimeError("invalid_reuters_response")
rr={};matched=0;not_matched=0
for x in raw:
    if (x.get("provider") or {}).get("id")!="reuters":continue
    syms={canonical(s.get("symbol")) for s in x.get("relatedSymbols",[]) if isinstance(s,dict)} & scope
    if not syms:not_matched+=1;continue
    matched+=1
    try: when=dt.datetime.fromtimestamp(x["published"],dt.timezone.utc)
    except (ValueError,TypeError,KeyError):continue
    if not start<=when<=now:continue
    ident=str(x.get("id") or "")
    if ident:rr[ident]=row(ident,x.get("title"),when,syms,"Reuters")
report("REUTERS",list(rr.values()),{"returned":len(raw),"matched_all_dates":matched,"unmatched":not_matched,"total_available":data.get("total_available"),"has_more":data.get("has_more"),"requests":1})
def first(*names):return next((os.environ[n] for n in names if os.environ.get(n)),None)
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET")
if not key or not secret:raise RuntimeError("alpaca_credentials_missing")
ar={};pages=0;token=None;seen=set()
while pages<8:
    p={"start":start.isoformat(),"end":now.isoformat(),"limit":50,"include_content":"false","sort":"desc","symbols":",".join(alpaca_symbols)}
    if token:p["page_token"]=token
    d=get("https://data.alpaca.markets/v1beta1/news",p,{"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    pages+=1
    for x in d.get("news",[]):
        syms={canonical(s) for s in x.get("symbols",[])} & scope
        try:when=dt.datetime.fromisoformat(x["created_at"].replace("Z","+00:00"))
        except (ValueError,TypeError,KeyError):continue
        ident=str(x.get("id") or "")
        if syms and ident and start<=when<=now:ar[ident]=row(ident,x.get("headline"),when,syms,x.get("source"))
    token=d.get("next_page_token")
    if not token or token in seen:break
    seen.add(token)
report("ALPACA",list(ar.values()),{"requests":pages,"more_pages":bool(token),"providers":dict(collections.Counter(x["provider"] for x in ar.values()))})
emit("NO_AI_NO_PUBLICATION",True)
