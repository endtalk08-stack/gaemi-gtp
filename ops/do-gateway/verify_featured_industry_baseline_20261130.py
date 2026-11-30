"""Read-only actual server baseline for featured heatmap stocks, no new subscriptions."""
import hashlib, json, subprocess, urllib.request
from pathlib import Path
APP=Path("/opt/gaemigtp-news/app")
DATA=Path("/var/lib/gaemigtp-news")
WANTED=("NVDA","TSM","AVGO","AMD","MU","SKHY","ANT","MSFT","AAPL","PLTR","ORCL","CRM")
EXPECTED={"backend/kiwoom_us_top20_api.py":"2086fd7b040164b1d63b086573e789feae9c029a",
"backend/kiwoom_us_live_prices.py":"b3c1d3f661ead04336edd0d378b0ba35c5cbb5b4",
"backend/providers/kiwoom_us_industries.py":"bebcba7f7d97de42f5b652c2b7cea559de9c7ac2"}
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def bare(s): return str(s or "").upper().removesuffix(".O").removesuffix(".N").removesuffix(".K")
def load(p): return json.loads(p.read_text(encoding="utf-8"))
def get(url):
    with urllib.request.urlopen(url,timeout=40) as response: return json.load(response)
for rel,expected in EXPECTED.items():
    raw=(APP/rel).read_bytes()
    digest=hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()
    emit("SOURCE",{"path":rel,"sha":digest,"matches_main":digest==expected})
for unit in ("gaemigtp-kiwoom-us-top20-api.service","gaemigtp-kiwoom-us-top20-https.service","gaemigtp-kiwoom-us-value.timer"):
    r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,MainPID"],capture_output=True,text=True,timeout=8)
    emit("UNIT",{"unit":unit,"state":r.stdout.splitlines()})
rankings={}
for n in (20,100):
    data=load(DATA/("kiwoom-us-top"+str(n)+"-news.json"))
    rankings[n]={bare(r.get("symbol")):r for r in data.get("items",[]) if isinstance(r,dict)}
    emit("RANKING",{"count":len(rankings[n]),"limit":n,"captured_at":data.get("captured_at")})
industry={}
try:
    data=get("https://quotes.gaemigtp.com/market/us-industries?include_stocks=1&view=heatmap")
    for sector in data.get("items",[]):
        key=sector.get("key")
        for stock in sector.get("stocks",[]):
            symbol=bare(stock.get("symbol"))
            industry.setdefault(symbol,[]).append({"key":key,"exchange":stock.get("exchange"),"symbol":stock.get("symbol"),"price_present":isinstance(stock.get("price"),(int,float)),"change_present":isinstance(stock.get("change_pct"),(int,float))})
    emit("INDUSTRY_COUNT",len(industry))
except Exception as exc: emit("INDUSTRY_ERROR",type(exc).__name__)
catalog={}
try:
    data=get("https://gaemigtp-main.pages.dev/stocks/us/instruments.json")
    for stock in data.get("items",[]):
        symbol=bare(stock.get("symbol"))
        if symbol in WANTED:
            catalog[symbol]={k:stock.get(k) for k in ("symbol","name","exchange","industry","market")}
except Exception as exc: emit("CATALOG_ERROR",type(exc).__name__)
for symbol in WANTED:
    emit("FEATURED",{"symbol":symbol,"industry":industry.get(symbol,[]),
        "top20":{k:rankings[20][symbol].get(k) for k in ("rank","symbol","exchange","name")} if symbol in rankings[20] else None,
        "top100":{k:rankings[100][symbol].get(k) for k in ("rank","symbol","exchange","name")} if symbol in rankings[100] else None,
        "catalog":catalog.get(symbol)})
print("READ_ONLY_COMPLETE",flush=True)
