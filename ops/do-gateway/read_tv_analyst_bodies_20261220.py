"""Read-only: do TradingView broker-action (analyst rating) stories carry the analyst's reason
in the body? Fetches the US stock list once and up to 5 detail pages. Prints titles and short
body text only. No AI, no publish, no state writes."""
import sys, json, urllib.request, urllib.parse, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
from backend.us_analyst_news import BROKER
from backend.us_reuters_own_news import text_of

KEY = api_key()
BASE = "https://api.tradingviewapi.com/api/news"


def get(path, params=None):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    try:
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "User-Agent": "gaemiGTP-news/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"_http": e.code}
    except Exception as e:
        return {"_error": type(e).__name__}


rows = (get("/stock", {"lang": "ko", "market_country": "US"}).get("data") or {}).get("items") or []
picks = [r for r in rows if isinstance(r, dict) and str((r.get("provider") or {}).get("id", "")).startswith("tradingview")
         and BROKER.search(r.get("title") or "")]
print("list", len(rows), "broker_matches", len(picks))
for r in picks[:5]:
    d = get("/" + urllib.parse.quote(str(r.get("id")), safe=""))
    data = d.get("data") if isinstance(d, dict) else None
    if not isinstance(data, dict):
        print("--- detail_fail", {k: v for k, v in d.items() if k.startswith("_")}); continue
    body = text_of(data.get("astDescription")) or text_of(data.get("description"))
    print("---", r.get("title"))
    print("len", len(body), "|", body[:700])
