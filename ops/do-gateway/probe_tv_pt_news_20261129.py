"""Read-only (2 requests): TradingView-made price-target items in the US stock news (Korean), and one body."""
import collections, datetime as dt, json, pathlib, re, urllib.parse, urllib.request
key = next(m.group(1).strip() for m in (re.match(r"^TRADINGVIEW_API_KEY=(.*)$", l.strip())
           for l in pathlib.Path("/var/lib/gaemigtp-news/tradingview.env").read_text().splitlines()) if m)
def get(path, **q):
    req = urllib.request.Request("https://api.tradingviewapi.com" + path + "?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)
items = (get("/api/news/stock", lang="ko", market_country="US").get("data") or {}).get("items") or []
tv = [i for i in items if (i.get("provider") or {}).get("id") == "tradingview" or (i.get("provider") or {}).get("name") == "TradingView"]
print("ITEMS %d tradingview=%d providers=%s" % (len(items), len(tv), dict(collections.Counter((i.get("provider") or {}).get("id") for i in items))), flush=True)
KST = dt.timezone(dt.timedelta(hours=9))
for i in tv[:25]:
    print("PT %s | %s | %s | %s" % (dt.datetime.fromtimestamp(i["published"], KST).strftime("%m-%d %H:%M"), i["title"],
          ",".join(s["symbol"] for s in i.get("relatedSymbols") or []), i.get("id")), flush=True)
if tv:
    d = get("/api/news/" + urllib.parse.quote(tv[0]["id"], safe=""), lang="ko").get("data") or {}
    print("BODY_TITLE " + str(d.get("title")), flush=True)
    print("BODY_SHORT " + str(d.get("shortDescription"))[:700], flush=True)
    print("BODY_TAGS " + json.dumps(d.get("tags"), ensure_ascii=False)[:300], flush=True)
