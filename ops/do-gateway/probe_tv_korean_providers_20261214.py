"""Read-only: (1) what the live site news route publishes today, by source and category;
(2) every Korean-language provider TradingView returns, and whether provider= filters by
newspaper. About 50 list requests, no detail calls, no AI, no writes."""
import sys, json, re, collections, urllib.request, urllib.parse, urllib.error, datetime as dt
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

KEY = api_key()
BASE = "https://api.tradingviewapi.com/api"
KST = dt.timezone(dt.timedelta(hours=9))
US_SYM = re.compile(r"^(NASDAQ|NYSE|AMEX|NYSEARCA|BATS|CBOE|OTC):")


def call(url, auth=True):
    try:
        h = {"User-Agent": "gaemiGTP-news/1.0"}
        if auth:
            h["Authorization"] = "Bearer " + KEY
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"_http": e.code, "_body": e.read(200).decode("utf-8", "replace")}
    except Exception as e:
        return {"_error": type(e).__name__, "_detail": str(e)[:150]}


def tv(path, params):
    return call(BASE + path + ("?" + urllib.parse.urlencode(params) if params else ""))


def items(d):
    return ((d.get("data") or {}).get("items") or []) if isinstance(d, dict) else []


def pid(r):
    p = r.get("provider") or {}
    return str(p.get("id")), str(p.get("name"))


ALL = {}


def show(label, d):
    rows = items(d)
    pc = collections.Counter(pid(r) for r in rows)
    for r in rows:
        key = pid(r)
        b = ALL.setdefault(key, {"count": 0, "us": 0, "ex": []})
        b["count"] += 1
        b["us"] += any(US_SYM.match(str((s or {}).get("symbol", ""))) for s in r.get("relatedSymbols") or [])
        if len(b["ex"]) < 3 and r.get("title") not in b["ex"]:
            b["ex"].append(r.get("title"))
    err = {k: d[k] for k in ("_http", "_body", "_error", "_detail") if isinstance(d, dict) and k in d}
    print("PROBE=" + json.dumps({"req": label, "count": len(rows), "providers": [f"{i}|{n}|{c}" for (i, n), c in pc.most_common()],
          "total_available": (d.get("data") or {}).get("total_available") if isinstance(d, dict) and isinstance(d.get("data"), dict) else None,
          **err}, ensure_ascii=False), flush=True)
    return rows


# 1) Live site news route.
site = call("https://gaemigtp-main.pages.dev/news/macro/us", auth=False)
rows = site.get("items") if isinstance(site, dict) else None
if isinstance(rows, list):
    c = collections.Counter((str(r.get("source")), str(r.get("category"))) for r in rows)
    print("SITE=" + json.dumps({"count": len(rows), "keys": sorted({k for r in rows for k in r})[:30],
          "by_source_category": [f"{s}|{k}|{n}" for (s, k), n in c.most_common(60)],
          "sample": [{x: r.get(x) for x in ("source", "category", "title", "published_at", "tickers")} for r in rows[:12]]}, ensure_ascii=False), flush=True)
else:
    print("SITE=" + json.dumps({"raw_type": type(site).__name__, "head": json.dumps(site, ensure_ascii=False)[:400]}, ensure_ascii=False), flush=True)

# 2a) Is there a provider list endpoint?
for path in ("/news/providers", "/providers", "/news/provider"):
    d = tv(path, {"lang": "ko"})
    print("PROVIDER_LIST=" + json.dumps({"path": path, "head": json.dumps(d, ensure_ascii=False)[:1500]}, ensure_ascii=False), flush=True)

# 2b) Korean lists in other regions/sections.
for label, path, params in [
    ("base_ko", "/news", {"lang": "ko", "paginate": "true", "limit": 200}),
    ("base_ko_offset200", "/news", {"lang": "ko", "paginate": "true", "limit": 200, "offset": 200}),
    ("base_ko_KR", "/news", {"lang": "ko", "market_country": "KR", "paginate": "true", "limit": 200}),
    ("stock_ko_KR", "/news/stock", {"lang": "ko", "market_country": "KR"}),
    ("stock_ko_all", "/news/stock", {"lang": "ko"}),
    ("economic_ko", "/news/economic", {"lang": "ko"}),
    ("index_ko", "/news/index", {"lang": "ko"}),
    ("forex_ko", "/news/forex", {"lang": "ko"}),
    ("bond_ko", "/news/bond", {"lang": "ko"}),
    ("futures_ko", "/news/futures", {"lang": "ko"}),
    ("etf_ko", "/news/etf", {"lang": "ko"}),
    ("sym_samsung_ko", "/news", {"symbol": "KRX:005930", "lang": "ko", "paginate": "true", "limit": 100}),
    ("sym_kospi_ko", "/news", {"symbol": "KRX:KOSPI", "lang": "ko", "paginate": "true", "limit": 100}),
    ("sym_usdkrw_ko", "/news", {"symbol": "FX_IDC:USDKRW", "lang": "ko", "paginate": "true", "limit": 100}),
    ("sym_aapl_ko", "/news", {"symbol": "NASDAQ:AAPL", "lang": "ko", "paginate": "true", "limit": 100}),
]:
    show(label, tv(path, params))

# 2c) Does provider= select one newspaper? Known ids first (control), then Korean guesses.
GUESSES = ["reuters", "hankyung", "coinness", "yonhap", "yna", "yonhapnews", "yonhap_infomax", "yonhapinfomax", "infomax",
           "einfomax", "edaily", "newspim", "mk", "maeil", "maeilbusiness", "sedaily", "seoul_economic", "mt", "moneytoday",
           "asiae", "asiae_economy", "fnnews", "newsis", "news1", "etoday", "heraldcorp", "herald", "chosunbiz", "bizwatch",
           "thebell", "inews24", "ajunews", "hankooki", "sbsbiz", "wowtv", "kedglobal", "businesspost"]
for g in GUESSES:
    show("provider=" + g, tv("/news", {"lang": "ko", "provider": g, "paginate": "true", "limit": 20}))

print("ALL_KO_PROVIDERS=" + json.dumps([{"id": i, "name": n, **v} for (i, n), v in sorted(ALL.items(), key=lambda x: -x[1]["count"])], ensure_ascii=False), flush=True)
print("NO_AI_NO_PRODUCTION_WRITE=1", flush=True)
