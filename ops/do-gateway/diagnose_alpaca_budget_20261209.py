"""Read-only actual 24h usage and local budget gate diagnosis. No provider calls."""
import datetime as dt, json, sqlite3, sys, time, pathlib, hashlib
APP=pathlib.Path("/opt/gaemigtp-news/app")
sys.path.insert(0,str(APP))
sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
from backend.us_alpaca_public_export import cached_profiles, shared_profiles
KST=dt.timezone(dt.timedelta(hours=9))
def iso(t): return dt.datetime.fromtimestamp(t,KST).isoformat(timespec="seconds") if t else None
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False,default=str),flush=True)
db=sqlite3.connect((p.ROOT/"pilot.sqlite3").as_uri()+"?mode=ro",uri=True,timeout=5)
db.execute("PRAGMA query_only=ON")
now=time.time()
usage=db.execute("SELECT at,reserved,actual FROM usage ORDER BY at").fetchall()
control=dict(db.execute("SELECT key,value FROM control"))
metrics=dict(db.execute("SELECT key,value FROM metrics"))
emit("DEPLOYED",{"model":p.MODEL,"daily_tokens":p.DAILY_TOKENS,"minute_tokens":p.MINUTE_TOKENS,"daily_requests":p.DAILY_REQUESTS,"max_output":p.MAX_OUTPUT,"sha256":hashlib.sha256(pathlib.Path(p.__file__).read_bytes()).hexdigest()})
emit("CONTROL", {k:iso(v) for k,v in control.items()})
emit("METRICS",metrics)
rows=db.execute("SELECT id,input,created,ticker FROM news WHERE status='queued' AND created>? ORDER BY created LIMIT 3",(now-p.DAY,)).fetchall()
profiles={**cached_profiles(db),**shared_profiles(p.ROOT/"pilot.sqlite3")}
try:names=p.ranking()
except Exception:names={}
amount=None
while rows:
    inputs=[dict(json.loads(x[1]),id=i+1) for i,x in enumerate(rows)]
    for inp in inputs:
        syms=inp.get("tickers") or [inp["ticker"]]
        inp["company_profiles"]={s:profiles[s] for s in syms if s in profiles}
        inp["missing_profiles"]=[s for s in syms if s not in profiles]
        inp["company_names"]={s:names.get(s,inp["name"] if s==inp["ticker"] else s) for s in syms}
    payload={"model":p.MODEL,"messages":[{"role":"system","content":p.PROMPT},{"role":"user","content":json.dumps(inputs,ensure_ascii=False)}],"max_completion_tokens":p.MAX_OUTPUT,"temperature":0.2,"reasoning_effort":"none","response_format":{"type":"json_object"},"stream":False}
    raw=json.dumps(payload,ensure_ascii=False).encode()
    amount=len(raw)+p.MAX_OUTPUT+256
    if amount<=p.MINUTE_TOKENS:break
    rows.pop()
emit("NEXT_BATCH",{"ids":[r[0] for r in rows],"tickers":[r[3] for r in rows],"reserved":amount,"utf8_bytes":len(raw) if amount else None,"prompt_bytes":len(p.PROMPT.encode()),"prompt_characters":len(p.PROMPT)})
def snapshot(t,amt):
    live=[u for u in usage if t-p.DAY<u[0]<=t]
    minute=[u for u in live if u[0]>t-60]
    reserved=sum(u[1] for u in live)
    actual=sum(u[2] or 0 for u in live)
    count=len(live)
    blockers=[]
    if amt:
        if amt>p.MINUTE_TOKENS: blockers.append("single_request_over_minute_budget")
        if sum(u[1] for u in minute)+amt>p.MINUTE_TOKENS: blockers.append("minute_reserved_budget")
        if reserved+amt>p.DAILY_TOKENS: blockers.append("rolling_24h_reserved_budget")
        if count>=p.DAILY_REQUESTS: blockers.append("rolling_24h_request_count")
        if minute: blockers.append("minimum_60s_interval")
    return {"at":iso(t),"requests":count,"reserved":reserved,"actual":actual,"actual_unknown":sum(u[2] is None for u in live),"reserved_remaining":p.DAILY_TOKENS-reserved,"actual_remaining_under_local_cap":p.DAILY_TOKENS-actual,"blockers_using_next_batch":blockers,"oldest":iso(live[0][0]) if live else None,"last":iso(live[-1][0]) if live else None}
start=dt.datetime(2026,12,8,23,31,tzinfo=KST).timestamp()
points=[start,start+180]+[dt.datetime(2026,12,9,h,m,tzinfo=KST).timestamp() for h,m in [(0,0),(1,3),(1,35),(2,0),(3,0),(4,4),(4,6),(4,52)]]
emit("ROLLING_SNAPSHOTS",[snapshot(t,amount) for t in points if t<=now]+[snapshot(now,amount)])
emit("ACTUAL_CALLS_SINCE_23_31",[[iso(a),b,c] for a,b,c in usage if a>=start])
emit("LAST_24H_ALL_CALLS",[[iso(a),b,c] for a,b,c in usage if a>now-p.DAY])
if amount and rows:
    for t in sorted({now,*[a+p.DAY+1 for a,b,c in usage if a+p.DAY>=now],*[a+61 for a,b,c in usage if a+61>=now],control.get("pause",0)+1}):
        if t<now or t<control.get("pause",0):continue
        if not snapshot(t,amount)["blockers_using_next_batch"]:
            emit("NEXT_LOCAL_SLOT_ESTIMATE",snapshot(t,amount));break
emit("QUEUE",db.execute("SELECT status,count(*) FROM news GROUP BY status").fetchall())
db.close()
