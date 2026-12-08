"""Read-only Alpaca origin/queue diagnosis for 2026-12-09 KST. No AI calls or publishing."""
import collections, datetime as dt, json, os, pathlib, re, sqlite3, urllib.request, urllib.parse, urllib.error
UTC=dt.timezone.utc
KST=dt.timezone(dt.timedelta(hours=9))
START=dt.datetime(2026,12,8,14,31,tzinfo=UTC)
END=dt.datetime(2026,12,8,19,6,tzinfo=UTC)
ROOT=pathlib.Path("/var/lib/gaemigtp-news")
def emit(key,value): print(key+"="+json.dumps(value,ensure_ascii=False,default=str),flush=True)
def time_of(x): return dt.datetime.fromisoformat(str(x).replace("Z","+00:00")).timestamp()
def hour(x): return dt.datetime.fromtimestamp(x,KST).strftime("%Y-%m-%d %H:00")
def first(*names): return next((os.environ[n] for n in names if os.environ.get(n)),None)
rank=json.loads((ROOT/"kiwoom-us-top100-news.json").read_text())
top={str(x["symbol"]).upper() for x in rank["items"]}
emit("CURRENT_RANKING",{"count":len(top),"source":rank.get("source"),"generated_at":rank.get("generated_at"),"historical":False})
db=sqlite3.connect((ROOT/"alpaca-private/pilot.sqlite3").as_uri()+"?mode=ro",uri=True,timeout=5)
db.execute("PRAGMA query_only=ON")
rows=db.execute("SELECT id,created,recorded,ticker,status,title FROM news WHERE created>=? AND created<? ORDER BY created",(START.timestamp(),END.timestamp())).fetchall()
states={str(r[0]):r[4] for r in rows}
emit("DB_BY_SOURCE_HOUR",dict(collections.Counter(hour(r[1])+" "+r[4] for r in rows)))
emit("DB_BY_RECEIPT_HOUR",dict(collections.Counter(hour(r[2])+" "+r[4] for r in rows)))
emit("DB_SAMPLE",[(r[0],dt.datetime.fromtimestamp(r[1],KST).isoformat(),dt.datetime.fromtimestamp(r[2],KST).isoformat(),r[3],r[4],r[5][:180]) for r in rows[:100]])
emit("DB_METRICS_CUMULATIVE",dict(db.execute("SELECT key,value FROM metrics")))
emit("DB_CONTROL",dict(db.execute("SELECT key,value FROM control")))
emit("AI_USAGE_BY_HOUR",db.execute("SELECT strftime('%Y-%m-%d %H:00',at,'unixepoch','+9 hours'),count(*),sum(reserved),sum(actual) FROM usage WHERE at>=? AND at<? GROUP BY 1",(START.timestamp(),END.timestamp())).fetchall())
emit("DB_LATEST_BY_STATUS",db.execute("SELECT status,count(*),max(created),max(recorded) FROM news GROUP BY status").fetchall())
db.close()
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
if not key or not secret: raise SystemExit("ALPACA_API_CREDENTIALS_UNAVAILABLE")
q={"start":START.isoformat(),"end":END.isoformat(),"limit":50,"include_content":"true","sort":"asc"}
exclude=re.compile(r"\b(?:downgrades?|upgrades?|price target|price objective|initiates coverage|reiterates? (?:buy|hold|sell)|quarterly (?:earnings|results)|quarter results|earnings (?:report|release|preview)|q[1-4] (?:earnings|results))\b",re.I)
seen=set(); counts=collections.Counter(); sources=collections.Counter(); missing=[]; complete=False
for page in range(30):
    req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=8) as res: data=json.load(res)
    except urllib.error.HTTPError as e:
        emit("ALPACA_HTTP_ERROR",e.code); break
    except Exception as e:
        emit("ALPACA_QUERY_ERROR",type(e).__name__); break
    for x in data.get("news",[]):
        i=str(x.get("id"))
        if i in seen: continue
        seen.add(i)
        try: h=hour(time_of(x.get("created_at")))
        except (ValueError,TypeError): h="invalid_time"
        counts[h+" raw"]+=1; sources[str(x.get("source"))]+=1
        syms=top.intersection(str(s).upper() for s in x.get("symbols",[]))
        if i in states: reason="db_"+states[i]
        elif not syms: reason="outside_current_top100"
        elif exclude.search(str(x.get("headline") or "")): reason="excluded_category"
        elif not (x.get("summary") or x.get("content")): reason="no_content"
        else:
            reason="eligible_current_top100_missing_db"
            if len(missing)<100: missing.append({"id":i,"time":x.get("created_at"),"symbols":sorted(syms),"headline":str(x.get("headline") or "")[:180]})
        counts[h+" "+reason]+=1
    token=data.get("next_page_token")
    if not token: complete=True; break
    q["page_token"]=token
emit("ALPACA_ORIGIN",{"complete":complete,"pages":page+1,"unique":len(seen),"sources":dict(sources),"hourly":dict(counts)})
emit("ALPACA_MISSING_CANDIDATES",missing)
if not complete: raise SystemExit("ALPACA_QUERY_INCOMPLETE")
