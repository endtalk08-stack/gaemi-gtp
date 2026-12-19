"""Read-only: two sample calls to see what our plan returns for technical analysis and the
option chain (AAPL). Prints status and a short shape of each answer, never the key."""
import json, sys, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

KEY = api_key()


def get(path):
    req = urllib.request.Request("https://api.tradingviewapi.com/api/" + path,
                                 headers={"Authorization": "Bearer " + KEY, "User-Agent": "gaemiGTP-news/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.read(400_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(600).decode("utf-8", "replace")
    except Exception as e:
        return type(e).__name__, ""


for path in ("ta/NASDAQ:AAPL", "ta/NASDAQ:AAPL/indicators?interval=1d", "options/NASDAQ:AAPL"):
    code, body = get(path)
    print("==", path, code, len(body))
    print(body[:1500])
