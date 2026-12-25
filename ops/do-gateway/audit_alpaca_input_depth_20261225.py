"""Read-only, bounded audit. Never invoke AI, publish, or change a database."""
import datetime as dt, html, json, os, re, sqlite3, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path
def clean(s):
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",str(s or "")))).strip()
def log(k,v):
    print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
now=time.time()
db_path=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True) as db:
    rows=db.execute("SELECT id,created,ticker,input,result FROM news WHERE status='private_ready' AND created>=? ORDER BY created DESC LIMIT 200",(now-86400,)).fetchall()
stats=Counter(); by_cat={}; examples=[]; raw_by_id={}
for ident,created,ticker,inp,out in rows:
    try: x,y=json.loads(inp),json.loads(out)
    except (ValueError,TypeError): continue
    s,b=clean(x.get("summary")),clean(x.get("body"))
    cat=y.get("category",""); k=str(ident)
    stats["rows"]+=1;stats["summary_300"]+=len(s)==300;stats["body_250"]+=len(b)==250
    stats["body_missing"]+=not b;stats["summary_missing"]+=not s
    src={"id":k,"ticker":ticker,"category":cat,"created":dt.datetime.fromtimestamp(created,dt.timezone.utc).isoformat(),"stored_summary_chars":len(s),"stored_body_chars":len(b),"output_chars":len(clean(y.get("summary"))),"output_title":y.get("title"),"stored_summary":s,"stored_body":b}
    raw_by_id[k]=src
    if cat not in by_cat: by_cat[cat]=src; examples.append(src)
log("ALPACA_INPUT_STATS",dict(stats))
# Only one existing authorized market-news read (no prices, no AI, no writes).
key=next((os.environ[k] for k in ("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY") if os.environ.get(k)),None)
secret=next((os.environ[k] for k in ("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET") if os.environ.get(k)),None)
if key and secret and examples:
    q={"start":dt.datetime.fromtimestamp(now-86400,dt.timezone.utc).isoformat(),"end":dt.datetime.fromtimestamp(now,dt.timezone.utc).isoformat(),"limit":50,"include_content":"true","sort":"desc","symbols":",".join(sorted({x["ticker"] for x in examples}))}
    try:
        req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
        with urllib.request.urlopen(req,timeout=15) as res: d=json.load(res)
        found=[]
        for a in d.get("news",[]):
            k=str(a.get("id"))
            if k not in raw_by_id:continue
            x=raw_by_id[k]; s,b=clean(a.get("summary")),clean(a.get("content"))
            found.append({"id":k,"category":x["category"],"title":x["output_title"],"api_summary_chars":len(s),"api_body_chars":len(b),"stored_summary_chars":x["stored_summary_chars"],"stored_body_chars":x["stored_body_chars"],"output_chars":x["output_chars"],"provider":a.get("source"),"extra_summary_preview":s[300:480],"extra_body_preview":b[250:550]})
        log("ALPACA_ORIGINAL_MATCHES",found[:12])
        log("ALPACA_ORIGINAL_MATCH_COUNT",len(found))
    except Exception as e:log("ALPACA_ORIGINAL_READ_ERROR",type(e).__name__)
else:log("ALPACA_ORIGINAL_READ_SKIPPED","credentials_or_samples_unavailable")
log("ALPACA_STORED_EXAMPLES",[{k:v for k,v in a.items() if k not in ("stored_summary","stored_body")} for a in examples])
