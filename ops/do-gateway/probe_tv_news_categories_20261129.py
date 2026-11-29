"""Read-only sample (9 requests): each TradingView news category in Korean (US market) + one detail.
Prints counts, providers, urgency/permission, related symbols and the first titles. Nothing is stored."""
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
first_id = None
for cat in ("stock", "economic", "index", "etf", "bond", "futures", "forex", "crypto"):
    try:
        items = (get("/api/news/" + cat, lang="ko", market_country="US").get("data") or {}).get("items") or []
    except Exception as exc:
        print("CAT %s ERROR %s" % (cat, exc), flush=True); continue
    prov = collections.Counter((i.get("provider") or {}).get("name") for i in items)
    perm = collections.Counter(i.get("permission") for i in items)
    urg = collections.Counter(i.get("urgency") for i in items)
    with_sym = sum(1 for i in items if i.get("relatedSymbols"))
    times = [i.get("published") for i in items if i.get("published")]
    span = "%s~%s" % (dt.datetime.fromtimestamp(min(times), KST).strftime("%m-%d %H:%M"), dt.datetime.fromtimestamp(max(times), KST).strftime("%m-%d %H:%M")) if times else "-"
    print("CAT %s items=%d with_symbols=%d span=%s providers=%s permission=%s urgency=%s" % (
        cat, len(items), with_sym, span, dict(prov.most_common(6)), dict(perm), dict(urg)), flush=True)
    for i in items[:8]:
        syms = ",".join(s.get("symbol", "") for s in (i.get("relatedSymbols") or [])[:3])
        print("   %s | %s | %s | %s" % (dt.datetime.fromtimestamp(i.get("published", 0), KST).strftime("%m-%d %H:%M"),
              (i.get("provider") or {}).get("name"), i.get("title", "")[:90], syms), flush=True)
    if first_id is None and items:
        first_id = items[0]["id"]
if first_id:
    d = get("/api/news/" + urllib.parse.quote(first_id, safe=""), lang="ko").get("data") or {}
    print("DETAIL keys=%s language=%s" % (sorted(d.keys()), d.get("language")), flush=True)
    print("DETAIL title=%s" % d.get("title"), flush=True)
    print("DETAIL short=%s" % (d.get("shortDescription") or "")[:300], flush=True)
    print("DETAIL copyright=%s" % (d.get("copyright") or "")[:150], flush=True)
