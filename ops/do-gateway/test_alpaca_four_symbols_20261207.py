"""One-time read-only news sample; no publication, state, or credential output."""
import os, json, datetime, urllib.request, urllib.parse, urllib.error

def first(*names):
    return next((os.environ[n] for n in names if os.environ.get(n)), None)

key = first("APCA_API_KEY_ID", "ALPACA_API_KEY_ID", "ALPACA_API_KEY", "ALPACA_KEY_ID", "ALPACA_KEY")
secret = first("APCA_API_SECRET_KEY", "ALPACA_API_SECRET_KEY", "ALPACA_API_SECRET", "ALPACA_SECRET_KEY", "ALPACA_SECRET")
if not key or not secret:
    print("ALPACA_TEST_BLOCKED=credentials_not_available_in_authorized_job_environment")
    raise SystemExit(2)

for symbol in ("MU","NVDA","AAPL","PLTR"):
    query = urllib.parse.urlencode({"symbols":symbol,"limit":3,"include_content":"true","sort":"desc","start":(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()})
    req = urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+query,headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=10) as res:
            data = json.load(res)
        rows = data.get("news",[])
        print("ALPACA_SAMPLE="+json.dumps({"symbol":symbol,"count":len(rows),"items":[{"headline":x.get("headline"),"source":x.get("source"),"created_at":x.get("created_at"),"symbols":x.get("symbols"),"summary_present":bool(x.get("summary")),"content_present":bool(x.get("content")),"url":x.get("url")} for x in rows]},ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as e:
        print("ALPACA_HTTP_ERROR="+str(e.code)+" symbol="+symbol,flush=True)
        if e.code in (401,403,429): break
    except Exception as e:
        print("ALPACA_QUERY_ERROR="+type(e).__name__+" symbol="+symbol,flush=True)
