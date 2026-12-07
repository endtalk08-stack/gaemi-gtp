"""Read-only diagnosis of missing merger news. No publication or AI requests."""
import json,os,sqlite3,datetime as dt,urllib.parse,urllib.request
from pathlib import Path
root=Path("/var/lib/gaemigtp-news")
rank=json.loads((root/"kiwoom-us-top100-news.json").read_text())
print("MERGER_RANK="+json.dumps({"generated_at":rank.get("generated_at"),"matches":[{k:r.get(k) for k in ("symbol","name","rank")} for r in rank.get("items",[]) if r.get("symbol") in ("TSLA","SPCX")]},ensure_ascii=False),flush=True)
with sqlite3.connect((root/"alpaca-private/pilot.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
    print("MERGER_DB="+json.dumps(db.execute("SELECT id,created,ticker,status,title FROM news WHERE lower(title) LIKE '%merger%' OR lower(title) LIKE '%spacex%'").fetchall(),ensure_ascii=False),flush=True)
def first(*names):return next((os.environ[n] for n in names if os.environ.get(n)),None)
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
q={"start":"2026-12-07T12:25:00Z","end":"2026-12-07T12:40:00Z","symbols":"TSLA,SPCX","limit":50,"include_content":"true"}
for _ in range(3):
    req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=15) as res:data=json.load(res)
    for r in data.get("news",[]):
        if "merger" in str(r.get("headline","")).lower():
            print("MERGER_RAW="+json.dumps({k:r.get(k) for k in ("id","headline","symbols","created_at","source")},ensure_ascii=False),flush=True)
    if not data.get("next_page_token"):break
    q["page_token"]=data["next_page_token"]
