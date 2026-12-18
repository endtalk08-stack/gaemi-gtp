"""Read-only: after PR #866 deploy, is the Alpaca AI worker calling Groq once a minute
and draining its queue? Reads the private SQLite DB read-only. No writes, no API calls."""
import datetime as dt, json, sqlite3, sys, time, pathlib
APP=pathlib.Path("/opt/gaemigtp-news/app")
sys.path.insert(0,str(APP))
sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
KST=dt.timezone(dt.timedelta(hours=9))
def iso(t): return dt.datetime.fromtimestamp(t,KST).isoformat(timespec="seconds") if t else None
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False,default=str),flush=True)
emit("CODE_HAS_LOCAL_CAPS",hasattr(p,"DAILY_REQUESTS"))
db=sqlite3.connect((p.ROOT/"pilot.sqlite3").as_uri()+"?mode=ro",uri=True,timeout=5)
db.execute("PRAGMA query_only=ON")
now=time.time();since=now-1800
emit("NOW",iso(now))
emit("CONTROL",{k:(iso(v) if k=="pause" else v) for k,v in db.execute("SELECT key,value FROM control")})
emit("QUEUE_BY_STATUS",dict(db.execute("SELECT status,count(*) FROM news WHERE created>? AND status IN ('queued','submitted','failed') GROUP BY status",(now-p.DAY,))))
emit("OLDEST_QUEUED",iso(db.execute("SELECT min(created) FROM news WHERE status='queued' AND created>?",(now-p.DAY,)).fetchone()[0]))
emit("GROQ_CALLS_LAST_30MIN",[[iso(a),actual] for a,actual in db.execute("SELECT at,actual FROM usage WHERE at>? ORDER BY at",(since,))])
emit("ANALYZED_LAST_30MIN",[[iso(an),st,round((an-c)/60,1)] for c,an,st in db.execute("SELECT created,analyzed_at,status FROM news WHERE analyzed_at>? ORDER BY analyzed_at",(since,))])
emit("METRICS_RATE_LIMIT_ERRORS",{k:v for k,v in db.execute("SELECT key,value FROM metrics") if k.startswith(("ai_","waiting","budget"))})
