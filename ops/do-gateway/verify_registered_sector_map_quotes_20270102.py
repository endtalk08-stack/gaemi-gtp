"""Read-only map readiness: one KIS batch for 30 KR codes, existing US
local quote cache and API response only. No TradingView calls or writes."""
import sys,os,shlex,json,math,pathlib,ssl,http.client,socket
sys.path.insert(0,"/opt/gaemigtp-news/app")
US={'AAPL': 'ND', 'MSFT': 'ND', 'NVDA': 'ND', 'GOOGL': 'ND', 'SPCX': 'ND', 'META': 'ND', 'AMZN': 'ND', 'TSLA': 'ND', 'HD': 'NY', 'BRKB': 'NY', 'JPM': 'NY', 'V': 'NY', 'LLY': 'NY', 'JNJ': 'NY', 'ABBV': 'NY', 'GE': 'NY', 'RTX': 'NY', 'CAT': 'NY', 'WMT': 'ND', 'COST': 'ND', 'KO': 'NY', 'XOM': 'NY', 'CVX': 'NY', 'COP': 'NY', 'LIN': 'ND', 'SCCO': 'NY', 'NEM': 'NY', 'NEE': 'NY', 'SO': 'NY', 'DUK': 'NY', 'WELL': 'NY', 'PLD': 'NY', 'EQIX': 'ND'}
KR=['005930', '000660', '009150', '017670', '030200', '032640', '005380', '000270', '012330', '402340', '032830', '105560', '207940', '068270', '196170', '373220', '028260', '012450', '033780', '278470', '090430', '096770', '010950', '005490', '051910', '010130', '015760', '036460', '395400', '012630']
for line in pathlib.Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            k,v=part.split("=",1)
            if k in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(k,v)
from backend.providers.kiwoom_kr_sectors import unified_fixed_quotes
try:
    q=unified_fixed_quotes(symbols=KR)
    print("KR_REP_QUOTE_CHECK="+json.dumps({"count":len(q),"quotes":q},ensure_ascii=False),flush=True)
except Exception as exc:
    print("KR_REP_QUOTE_ERROR="+type(exc).__name__+":"+str(exc)[:150],flush=True)
class Origin(http.client.HTTPSConnection):
    def connect(self):
        s=socket.create_connection(("127.0.0.1",443),timeout=12)
        self.sock=self._context.wrap_socket(s,server_hostname=self.host)
try:
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=45,context=ctx)
    try:
        c.request("GET","/market/us-industries?include_stocks=1&view=heatmap",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        res=c.getresponse();d=json.loads(res.read(2000000))
    finally:c.close()
    by={}
    for g in d.get("items",[]):
        for row in g.get("stocks",[])+g.get("featured_stocks",[]):
            if row.get("symbol") in US and row.get("exchange")==US[row["symbol"]]:
                prior=by.get(row["symbol"],{})
                if isinstance(row.get("change_pct"),(int,float)) or not prior:
                    by[row["symbol"]]={k:row.get(k) for k in ("symbol","name","exchange","price","change_pct","market_cap_usd","reference_close_date","market_session")}
    rank={}
    for n in (20,100):
        try:
            rr=json.loads(pathlib.Path(f"/var/lib/gaemigtp-news/kiwoom-us-top{n}-news.json").read_text())
            for row in rr.get("items",[]):
                if row.get("symbol") in US and row.get("exchange")==US[row["symbol"]]:
                    rank[row["symbol"]]={k:row.get(k) for k in ("symbol","name","exchange","rank")}
        except Exception:pass
    print("US_REP_QUOTE_CHECK="+json.dumps({"count":len(by),"rows":by,"known_rank_identities":rank,"remaining":sorted(set(US)-set(by)-set(rank))},ensure_ascii=False),flush=True)
except Exception as exc:print("US_REP_QUOTE_ERROR="+type(exc).__name__,flush=True)
