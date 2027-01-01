"""One-time read-only representative stock selection for the registered 11-sector map.
Exactly two existing TradingView Data API calls; no live quote polling or writes."""
import json,sys,urllib.request,urllib.error,collections,os
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
from backend.us_news_shared import read_r2_json
# Use the same existing R2 service credentials as the approved read-only
# retention probe. Never print keys or include them in outputs.
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text().splitlines():
    line=line.strip()
    if line and not line.startswith("#") and "=" in line:
        name,value=line.removeprefix("export ").split("=",1)
        if name.strip() in ("R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY"):
            os.environ.setdefault(name.strip(),value.strip().strip("'\""))
key=api_key()
if not key:raise SystemExit("no configured key")
registry=read_r2_json("private/industry/stock-classifications-v1.json")
if registry.get("schema_version")!=1:raise SystemExit("invalid registry")
for market,count_key in [('america','US'),('korea','KR')]:
    lookup={symbol:(g['sector'],g['industry']) for g in registry['groups'] for symbol in g[count_key]}
    req=urllib.request.Request("https://api.tradingviewapi.com/api/screener/scan",headers={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0","Content-Type":"application/json"},data=json.dumps({"market":market,"lang":"ko","range":[0,500],"fields":["ticker-view","name","description","sector","industry","type","market_cap_basic"],"sort":{"sortBy":"market_cap_basic","sortOrder":"desc"}}).encode(),method="POST")
    try:
        with urllib.request.urlopen(req,timeout=25) as resp:data=json.loads(resp.read(5_000_000))
    except urllib.error.HTTPError as e:
        print("SECTOR_CAP_STOP",e.code);break
    groups=collections.defaultdict(list)
    rows=data.get("data",{}).get("data",[])
    if not data.get("success") or not isinstance(rows,list) or not rows:raise ValueError("empty_or_invalid_response")
    last=None;seen=set()
    for row in rows:
        ticker=row.get("name");cap=row.get("market_cap_basic")
        if not isinstance(cap,(int,float)) or cap<=0:continue
        if last is not None and cap>last:raise ValueError("unsorted_marketcap")
        last=cap
        if row.get("type")!="stock" or ticker not in lookup or ticker in seen:continue
        if ticker in ('GOOG','BRK.B','BRK-B','005935'):continue
        seen.add(ticker);sector,industry=lookup[ticker]
        if len(groups[sector])<8:
            groups[sector].append({"ticker":ticker,"symbol":row.get("symbol"),"name":row.get("description"),"cap":cap,"registered_industry":industry,"source_industry":row.get("industry"),"source_sector":row.get("sector")})
    print("SECTOR_CAP_REPS="+json.dumps({"market":market,"rows":len(rows),"groups":dict(groups)},ensure_ascii=False,separators=(',',':')),flush=True)
