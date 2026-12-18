"""Read-only: 5 latest published Alpaca articles (stored input vs AI 2 lines, plus the
full original from Alpaca REST) and actual Groq token use. No writes, no AI calls."""
import datetime as dt, html, json, os, re, sqlite3, sys, time, pathlib, urllib.parse, urllib.request
APP=pathlib.Path("/opt/gaemigtp-news/app")
sys.path.insert(0,str(APP))
sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
KST=dt.timezone(dt.timedelta(hours=9))
def iso(t): return dt.datetime.fromtimestamp(t,KST).isoformat(timespec="seconds") if t else None
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False,default=str),flush=True)
def plain(s): return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s or ""))).strip()
db=sqlite3.connect((p.ROOT/"pilot.sqlite3").as_uri()+"?mode=ro",uri=True,timeout=5)
db.execute("PRAGMA query_only=ON")
now=time.time()
emit("LIMITS",{"model":p.MODEL,"daily_tokens":p.DAILY_TOKENS,"daily_requests":p.DAILY_REQUESTS,"minute_tokens":p.MINUTE_TOKENS,"max_output":p.MAX_OUTPUT})
emit("NEWS_24H_BY_STATUS",dict(db.execute("SELECT status,count(*) FROM news WHERE created>? GROUP BY status",(now-p.DAY,))))
emit("METRICS_CUMULATIVE",dict(db.execute("SELECT key,value FROM metrics")))
emit("CONTROL",{k:iso(v) for k,v in db.execute("SELECT key,value FROM control")})
usage=db.execute("SELECT at,reserved,actual FROM usage ORDER BY at").fetchall()
def charged(u): return u[2] if isinstance(u[2],int) and u[2]>0 else u[1]
last=[u for u in usage if u[0]>now-p.DAY]
emit("USAGE_LAST_24H",{"calls":len(last),"actual_sum":sum(u[2] or 0 for u in last),"actual_unknown":sum(1 for u in last if not u[2]),"charged_sum":sum(charged(u) for u in last),"reserved_sum":sum(u[1] for u in last),"per_call_actual_min":min([u[2] for u in last if u[2]] or [0]),"per_call_actual_max":max([u[2] for u in last if u[2]] or [0])})
days={}
for u in usage:
    d=dt.datetime.fromtimestamp(u[0],KST).date().isoformat()
    x=days.setdefault(d,{"calls":0,"actual":0,"charged":0})
    x["calls"]+=1;x["actual"]+=u[2] or 0;x["charged"]+=charged(u)
emit("USAGE_BY_KST_DAY_7D",days)
peak={"charged":0,"at":None};calls_max=0
for u in usage:
    w=[v for v in usage if u[0]-p.DAY<v[0]<=u[0]]
    c=sum(charged(v) for v in w)
    if c>peak["charged"]:peak={"charged":c,"calls_then":len(w),"at":iso(u[0])}
    calls_max=max(calls_max,len(w))
peak["calls_max"]=calls_max
emit("PEAK_ROLLING_24H_7D",peak)
emit("USAGE_RANGE",{"first":iso(usage[0][0]) if usage else None,"last":iso(usage[-1][0]) if usage else None})
rows=db.execute("SELECT id,created,ticker,input,result,source_url,analyzed_at FROM news WHERE status='private_ready' ORDER BY created DESC LIMIT 5").fetchall()
key=next((os.environ[n] for n in ("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY") if os.environ.get(n)),None)
secret=next((os.environ[n] for n in ("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET") if os.environ.get(n)),None)
emit("ALPACA_KEY_PRESENT",bool(key and secret))
for i,(ident,created,ticker,inp,res,url,an) in enumerate(rows,1):
    inp=json.loads(inp or "{}");res=json.loads(res or "{}")
    full=None
    if key and secret:
        try:
            q={"symbols":ticker,"start":dt.datetime.fromtimestamp(created-120,dt.timezone.utc).isoformat(),"end":dt.datetime.fromtimestamp(created+120,dt.timezone.utc).isoformat(),"limit":50,"include_content":"true"}
            req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
            with urllib.request.urlopen(req,timeout=15) as r:d=json.load(r)
            m=[n for n in d.get("news",[]) if str(n.get("id"))==str(ident)]
            if m:
                c=plain(m[0].get("content"))
                full={"headline":m[0].get("headline"),"summary":plain(m[0].get("summary")),"content_chars":len(c),"content":c[:3500],"source":m[0].get("source"),"symbols":m[0].get("symbols")}
            else:full={"error":"not_found"}
        except Exception as e:full={"error":type(e).__name__}
    emit("ARTICLE_%d"%i,{"created":iso(created),"analyzed":iso(an),"ticker":ticker,"tickers":inp.get("tickers"),"url":url,
        "ai_input":{"headline":inp.get("headline"),"summary":inp.get("summary"),"body":inp.get("body")},
        "ai_output":{"title":res.get("title"),"lines":res.get("lines"),"keyword":res.get("keyword"),"category":res.get("category")},
        "original_full":full})
db.close()
