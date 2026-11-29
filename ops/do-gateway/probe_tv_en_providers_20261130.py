"""Read-only (8 requests): providers per news category in English vs Korean (no country filter)."""
import collections, datetime as dt, json, pathlib, re, urllib.parse, urllib.request
key = ""
for line in pathlib.Path("/var/lib/gaemigtp-news/tradingview.env").read_text().splitlines():
    m = re.match(r"^TRADINGVIEW_API_KEY=(.*)$", line.strip())
    if m:
        key = m.group(1).strip()
def get(path, **params):
    url = "https://api.tradingviewapi.com" + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)
now = dt.datetime.now(dt.timezone.utc).timestamp()
for lang in ("en", "ko"):
    for cat in ("stock", "etf", "crypto", "economic"):
        try:
            items = (get("/api/news/" + cat, lang=lang).get("data") or {}).get("items") or []
        except Exception as exc:
            print("CAT %s %s ERROR %s" % (lang, cat, exc), flush=True); continue
        prov = collections.Counter((i.get("provider") or {}).get("name") for i in items)
        d24 = collections.Counter((i.get("provider") or {}).get("name") for i in items if now - i.get("published", 0) <= 86400)
        times = [i.get("published") for i in items if i.get("published")]
        hours = (max(times) - min(times)) / 3600 if times else 0
        print("CAT %s %s items=%d span_hours=%.0f providers=%s last24h=%s" % (lang, cat, len(items), hours, dict(prov.most_common(12)), dict(d24.most_common(12))), flush=True)
        for i in items[:4]:
            print("   %s | %s" % ((i.get("provider") or {}).get("name"), i.get("title", "")[:100]), flush=True)
