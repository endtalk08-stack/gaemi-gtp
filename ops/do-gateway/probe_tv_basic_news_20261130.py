"""Read-only sample (7 requests): stock/economic/bond/futures news in Korean (US) + 3 details.
Prints per-category counts in the last 24h/72h, providers and full sample rows. Nothing is stored."""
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
KST = dt.timezone(dt.timedelta(hours=9))
now = dt.datetime.now(dt.timezone.utc).timestamp()
details = []
for cat in ("stock", "economic", "bond", "futures"):
    items = (get("/api/news/" + cat, lang="ko", market_country="US").get("data") or {}).get("items") or []
    prov = collections.Counter((i.get("provider") or {}).get("name") for i in items)
    d24 = sum(1 for i in items if now - i.get("published", 0) <= 86400)
    d72 = sum(1 for i in items if now - i.get("published", 0) <= 3 * 86400)
    print("CAT %s items=%d last24h=%d last72h=%d providers=%s" % (cat, len(items), d24, d72, dict(prov.most_common(6))), flush=True)
    for i in items[:12]:
        syms = ",".join(s.get("symbol", "") for s in (i.get("relatedSymbols") or [])[:4])
        print("   %s | %s | %s | %s | keys=%s" % (dt.datetime.fromtimestamp(i.get("published", 0), KST).strftime("%m-%d %H:%M"),
              (i.get("provider") or {}).get("name"), i.get("title", "")[:100], syms, ",".join(sorted(i.keys()))[:200]), flush=True)
    for i in items:
        if (i.get("provider") or {}).get("id", "").startswith("tradingview"):
            continue
        details.append(i["id"]); break
for nid in details[:3]:
    d = get("/api/news/" + urllib.parse.quote(nid, safe=""), lang="ko").get("data") or {}
    print("DETAIL %s keys=%s" % (nid[:40], sorted(d.keys())), flush=True)
    print("   title=%s" % d.get("title"), flush=True)
    print("   short=%s" % (d.get("shortDescription") or "")[:400], flush=True)
    print("   copyright=%s" % (d.get("copyright") or "")[:150], flush=True)
