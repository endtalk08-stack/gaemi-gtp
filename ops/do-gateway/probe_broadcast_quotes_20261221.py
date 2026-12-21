"""Report metadata for the owner-requested broadcast quote check, not prices."""
import concurrent.futures
import datetime as dt
import http.client
import json
import re
import socket
import ssl
import subprocess
from zoneinfo import ZoneInfo

HOST = "quotes.gaemigtp.com"
ORIGIN = "https://gaemigtp-main.pages.dev"
URLS = {
    "health": "/health",
    "industry_etfs": "/market/us-industry-etf-quotes",
    "market_etfs": "/market/us-etf-quotes",
    "industries": "/market/us-industries?include_stocks=1&view=heatmap",
    "dxy": "/market/us-etf-quotes?indicator=dollar-index",
    "top100": "/market/trading-value?market=us",
}
def emit(kind, value):
    print(kind + "=" + json.dumps(value, separators=(",", ":")), flush=True)

def safe(s):
    s = str(s or "")
    return s if re.fullmatch(r"[A-Za-z0-9_.:+ -]{1,70}", s) else None

class OriginConnection(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection(("127.0.0.1", 443), timeout=12)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)

def check(key, route):
    conn = None
    try:
        ctx = ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
        ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        conn = OriginConnection(HOST, timeout=14, context=ctx)
        conn.request("GET", route, headers={"Origin": ORIGIN})
        response = conn.getresponse()
        doc = json.loads(response.read(1500000))
        rows = doc.get("items")
        rows = rows if isinstance(rows, list) else (list(rows.values()) if isinstance(rows, dict) else [])
        rows = [r for r in rows if isinstance(r, dict)]
        return {"route":key, "http":response.status,"ok":doc.get("ok"),"count":len(rows),
            "sample_keys": sorted(set().union(*(str(x) for x in rows[0].keys()))) if rows else [],
            "has_price":sum(any(r.get(f) is not None for f in ("price","last","current_price","value")) for r in rows),
            "has_change":sum(any(r.get(f) is not None for f in ("change_pct","changePct","rate")) for r in rows),
            "stale":sum(r.get("stale") is True for r in rows),
            "sessions":sorted(set(x for x in (safe(r.get("market_session") or r.get("session")) for r in rows) if x)),
            "sources":sorted(set(x for x in (safe(r.get("source")) for r in rows) if x))[:12],
            "top":{k:safe(doc.get(k)) for k in ("as_of","status","session","market_session","error","source","updated_at") if doc.get(k) is not None},
            "stamp_max":max((r.get("received_at_ms") for r in rows if isinstance(r.get("received_at_ms"),(int,float))),default=None)}
    except Exception as exc:
        return {"route":key,"error":type(exc).__name__}
    finally:
        if conn is not None:
            conn.close()

now = dt.datetime.now(dt.timezone.utc)
emit("QUOTE_TIME",{"kr":now.astimezone(ZoneInfo("Asia/Seoul")).isoformat(),"ny":now.astimezone(ZoneInfo("America/New_York")).isoformat()})
for unit in ("gaemigtp-kiwoom-us-top20-api.service","gaemigtp-kiwoom-us-top20-https.service","cloudflared.service","gaemigtp-broadcast-kr-popular.service"):
    p=subprocess.run(["systemctl","show",unit,"-p","ActiveState,SubState,ExecMainStartTimestamp,NRestarts"],capture_output=True,text=True,timeout=5)
    emit("QUOTE_SERVICE",{"unit":unit,"state":p.stdout.strip().splitlines()})
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for result in pool.map(lambda kv:check(*kv),URLS.items()):
        emit("QUOTE_HTTP",result)
