"""Read-only: sample values for the pre-market technical news (top 5 of the trading-value file),
plus the documented request body of /api/quote/batch. GET/POST reads only, no writes."""
import json, sys, urllib.parse, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

KEY = api_key()
H = {"Authorization": "Bearer " + KEY, "User-Agent": "gaemiGTP-news/1.0", "Content-Type": "application/json"}


def call(path, body=None):
    req = urllib.request.Request("https://api.tradingviewapi.com/api/" + path, headers=H,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {"_body": e.read(400).decode("utf-8", "replace")}


spec = json.load(urllib.request.urlopen(urllib.request.Request(
    "https://api.tradingviewapi.com/openapi.json", headers={"User-Agent": "gaemiGTP-news/1.0"}), timeout=30))
op = spec["paths"]["/api/quote/batch"]["post"]
print("BATCH_DOC", json.dumps(op.get("requestBody"), ensure_ascii=False)[:1500])
top = json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text(encoding="utf-8"))
rows = sorted(top.get("items") or [], key=lambda r: r.get("rank") or 999)[:5]
print("TOP5", top.get("captured_at"), [(r.get("rank"), r.get("symbol"), r.get("exchange"), r.get("name")) for r in rows])
for r in rows:
    sym = r["symbol"]
    c, q = call("quote/" + urllib.parse.quote(sym))
    qd = ((q.get("data") or {}).get("data") or {}) if isinstance(q, dict) else {}
    full = qd.get("pro_name") or ("%s:%s" % (qd.get("exchange"), sym))
    c2, ind = call("ta/" + urllib.parse.quote(full, safe=":") + "/indicators?fields=Recommend.All,RSI,SMA20,close")
    print("ROW", sym, full, c, c2, json.dumps({k: qd.get(k) for k in ("lp", "chp", "regular_close", "rtc", "rchp", "current_session", "exchange", "pro_name")}),
          json.dumps(ind.get("data")))
