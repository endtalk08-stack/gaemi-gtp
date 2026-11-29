"""Read-only (1 request): English stock news with market_country=US - providers, symbols' exchanges, samples."""
import collections, datetime as dt, json, re, urllib.parse, urllib.request
key = ""
for line in open("/var/lib/gaemigtp-news/tradingview.env"):
    m = re.match(r"^TRADINGVIEW_API_KEY=(.*)$", line.strip())
    if m: key = m.group(1).strip()
url = "https://api.tradingviewapi.com/api/news/stock?" + urllib.parse.urlencode({"lang": "en", "market_country": "US"})
req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
items = (json.load(urllib.request.urlopen(req, timeout=25)).get("data") or {}).get("items") or []
times = [i.get("published") for i in items if i.get("published")]
print("EN_US items=%d span_hours=%.0f" % (len(items), (max(times) - min(times)) / 3600 if times else 0))
print("PROVIDERS", dict(collections.Counter((i.get("provider") or {}).get("name") for i in items).most_common(15)))
ex = collections.Counter()
for i in items:
    syms = [s.get("symbol", "") for s in i.get("relatedSymbols") or []]
    ex.update({s.split(":")[0] for s in syms} or {"(none)"})
print("EXCHANGES", dict(ex.most_common(15)))
for i in items[:15]:
    syms = ",".join(s.get("symbol", "") for s in (i.get("relatedSymbols") or [])[:3])
    print("  %s | %s | %s" % ((i.get("provider") or {}).get("name"), i.get("title", "")[:90], syms))
