"""Read-only: how late Alpaca AI articles are published and why the worker pauses.
Reads the private SQLite DB (read-only) and the worker's journal. No writes, no API calls."""
import datetime as dt, json, re, sqlite3, subprocess, sys, time, pathlib
APP=pathlib.Path("/opt/gaemigtp-news/app")
sys.path.insert(0,str(APP))
sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
KST=dt.timezone(dt.timedelta(hours=9))
def iso(t): return dt.datetime.fromtimestamp(t,KST).isoformat(timespec="seconds") if t else None
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False,default=str),flush=True)
def bucket(h):
    for lim,name in ((1,"under_1h"),(3,"1_3h"),(6,"3_6h"),(12,"6_12h")):
        if h<lim:return name
    return "12h_plus"
db=sqlite3.connect((p.ROOT/"pilot.sqlite3").as_uri()+"?mode=ro",uri=True,timeout=5)
db.execute("PRAGMA query_only=ON")
now=time.time()
emit("NOW",iso(now))
emit("CONTROL",{k:iso(v) for k,v in db.execute("SELECT key,value FROM control")})
rows=db.execute("SELECT created,recorded,analyzed_at,status FROM news WHERE created>?",(now-p.DAY,)).fetchall()
emit("NEWS_24H_BY_STATUS",{s:sum(1 for r in rows if r[3]==s) for s in sorted({r[3] for r in rows})})
dist={};arrive={};wait={};hourly={}
for c,rec,an,st in rows:
    if an:
        h=(an-c)/3600;dist.setdefault(st,{}).setdefault(bucket(h),0);dist[st][bucket(h)]+=1
        if rec:w=(an-rec)/3600;wait[bucket(w)]=wait.get(bucket(w),0)+1
        k=dt.datetime.fromtimestamp(an,KST).strftime("%m-%d %H")
        x=hourly.setdefault(k,[0,0.0]);x[0]+=1;x[1]=max(x[1],round(h,1))
    if rec:arrive[bucket((rec-c)/3600)]=arrive.get(bucket((rec-c)/3600),0)+1
emit("DELAY_ARTICLE_TIME_TO_AI_DONE_BY_STATUS",dist)
emit("DELAY_ARRIVED_TO_AI_DONE",wait)
emit("DELAY_ALPACA_TIME_TO_ARRIVED",arrive)
emit("AI_DONE_PER_KST_HOUR_count_and_max_delay_h",dict(sorted(hourly.items())))
ready=sorted(((an-c)/3600) for c,rec,an,st in rows if st=="private_ready" and an)
if ready:emit("READY_DELAY_HOURS",{"count":len(ready),"median":round(ready[len(ready)//2],2),"max":round(ready[-1],2),"min":round(ready[0],2)})
q=[r for r in rows if r[3] in ("queued","submitted")]
emit("QUEUE_NOW",{"count":len(q),"oldest_article_time":iso(min(r[0] for r in q)) if q else None,"oldest_age_h":round((now-min(r[0] for r in q))/3600,2) if q else None})
usage=[u[0] for u in db.execute("SELECT at FROM usage WHERE at>? ORDER BY at",(now-2*p.DAY,))]
gaps=[[iso(a),iso(b),round((b-a)/60)] for a,b in zip(usage,usage[1:]) if b-a>=10*60]
if usage and now-usage[-1]>=600:gaps.append([iso(usage[-1]),"now",round((now-usage[-1])/60)])
emit("GROQ_CALL_GAPS_10MIN_PLUS_48H",gaps)
emit("GROQ_CALLS_48H",len(usage))
emit("METRICS_CUMULATIVE",dict(db.execute("SELECT key,value FROM metrics")))
db.close()
try:
    out=subprocess.run(["journalctl","-u","gaemigtp-alpaca-private.service","--since","-48h","-o","short-iso","--no-pager"],capture_output=True,text=True,timeout=60)
    lines=out.stdout.splitlines()
    emit("JOURNAL_READ",{"rc":out.returncode,"lines":len(lines),"stderr":out.stderr.strip()[:300]})
except Exception as e:
    lines=[];emit("JOURNAL_READ",{"error":type(e).__name__})
prev={};incs=[];usage_lines=[];other=[]
for ln in lines:
    m=re.match(r"(\S+)\s+\S+\s+[^:]+:\s?(.*)$",ln)
    if not m:continue
    t,msg=m.groups()
    if msg.startswith("PRIVATE_HEARTBEAT="):
        try:met=json.loads(msg.split("=",1)[1]).get("metrics",{})
        except Exception:continue
        for k,v in met.items():
            if (k.startswith("ai_") or k=="budget_blocked" or k.startswith("stream_error") or k.startswith("catchup")) and k in prev and v>prev[k]:
                if k!="budget_blocked":incs.append([t,k,v-prev[k]])
        prev={k:v for k,v in met.items()}
    elif msg.startswith("PRIVATE_AI_USAGE="):
        try:u=json.loads(msg.split("=",1)[1]);usage_lines.append([t,u.get("actual"),u.get("remaining_tokens_minute"),u.get("remaining_requests")])
        except Exception:pass
    elif not msg.startswith(("PRIVATE_RESULT=","PRIVATE_RECOVERY=")):
        other.append([t,msg[:300]])
emit("ERROR_COUNTER_INCREASES_FROM_HEARTBEAT",incs)
emit("AI_USAGE_LOG_time_actual_remainTokensMin_remainRequests",usage_lines)
emit("OTHER_LOG_LINES_LAST60",other[-60:])
