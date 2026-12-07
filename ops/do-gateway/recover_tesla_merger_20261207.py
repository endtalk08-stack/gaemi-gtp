"""Recover the single previously verified merger article using the existing queue and AI processor."""
import json, time, urllib.parse, urllib.request
from collections import Counter
import sys
sys.path.insert(0, '/opt/gaemigtp-news/app')
from backend.us_alpaca_private import ROOT, first, ranking, connect_db, accept, clean
ident="138231584"
names=ranking()
assert {"TSLA","SPCX"} <= names.keys(), "both_symbols_must_be_ranked"
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
assert key and secret, "credentials_missing"
query={"start":"2026-12-07T12:25:00Z","end":"2026-12-07T12:40:00Z","symbols":"TSLA,SPCX","limit":50,"include_content":"true"}
article=None
for _ in range(3):
    req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(query),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=15) as res:data=json.load(res)
    article=next((r for r in data.get("news",[]) if str(r.get("id"))==ident),None)
    if article or not data.get("next_page_token"):break
    query["page_token"]=data["next_page_token"]
assert article and clean(article.get("headline")).casefold()=="tesla and spacex terminate merger talks", "article_identity_changed"
assert "SPCX" in article.get("symbols",[]), "unexpected_symbols"
# Exact company names in this verified headline justify tagging both companies.
article=dict(article,symbols=["TSLA","SPCX"])
stats=Counter()
with connect_db(ROOT/"pilot.sqlite3") as db:
    existing=db.execute("SELECT status FROM news WHERE id=?",(ident,)).fetchone()
    if not existing:
        accept(db,article,names,time.time(),stats)
    row=db.execute("SELECT status,ticker,input FROM news WHERE id=?",(ident,)).fetchone()
    print("MERGER_RECOVERY="+json.dumps({"stats":dict(stats),"status":row[0] if row else None,"tickers":json.loads(row[2]).get("tickers") if row else [],"source":article.get("source"),"published_at":article.get("created_at")},ensure_ascii=False),flush=True)
    assert row, "target_not_queued"
    if row[0]=="queued":
        inp=json.loads(row[2]);inp["ticker"]="TSLA";inp["name"]=names["TSLA"];inp["tickers"]=["TSLA","SPCX"]
        db.execute("UPDATE news SET ticker=?,input=? WHERE id=? AND status='queued'",("TSLA",json.dumps(inp,ensure_ascii=False),ident))
        db.commit()
# The running daemon, not this script, invokes AI and publishes. Do not bypass its budget or duplicate checks.
for _ in range(15):
    with connect_db(ROOT/"pilot.sqlite3") as db:
        row=db.execute("SELECT status,result,input FROM news WHERE id=?",(ident,)).fetchone()
    if row and row[0] not in ("queued","submitted"):break
    time.sleep(3)
print("MERGER_RESULT="+json.dumps({"status":row[0],"result":json.loads(row[1]) if row[1] else None,"tickers":json.loads(row[2]).get("tickers")},ensure_ascii=False),flush=True)
