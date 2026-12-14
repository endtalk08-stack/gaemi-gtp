"""Read-only: which Korean-language news providers TradingView gives us, and what kinds of
headlines are worth keeping for US stocks. Reads the stored raw file and makes about a dozen
list/detail requests. No AI, no publish, no state writes."""
import sys, json, re, collections, urllib.request, urllib.parse, urllib.error, datetime as dt
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

KEY = api_key()
BASE = "https://api.tradingviewapi.com/api/news"
KST = dt.timezone(dt.timedelta(hours=9))
US_SYM = re.compile(r"^(NASDAQ|NYSE|AMEX|NYSEARCA|BATS|CBOE|OTC):")
KINDS = {
    "실적·가이던스": r"실적|매출|순이익|EPS|가이던스|전망치|분기|어닝",
    "목표가·투자의견": r"목표가|목표 주가|투자의견|상향|하향|매수|매도|중립|커버리지",
    "M&A·투자·지분": r"인수|합병|매각|지분|투자|출자|스핀오프|분사",
    "계약·제품·협력": r"계약|수주|공급|출시|협력|파트너|제휴|승인|FDA|임상",
    "규제·소송·조사": r"소송|규제|조사|제재|벌금|반독점|관세|수출통제|금지|합의",
    "자사주·배당·증자": r"자사주|배당|증자|공모|상장|IPO|분할|오퍼링",
    "경영진·인사": r"CEO|CFO|사임|선임|임명|경영진|이사회",
    "공시·보고서": r"8-K|10-Q|10-K|13F|공시|보고서 제출|SEC",
    "급등락·시세": r"급등|급락|상승|하락|신고가|신저가|%|주가",
    "거시·시장": r"연준|금리|CPI|고용|물가|국채|달러|증시|나스닥|S&P|다우",
}


def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "User-Agent": "gaemiGTP-news/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"_http": e.code, "_body": e.read(300).decode("utf-8", "replace")}
    except Exception as e:
        return {"_error": type(e).__name__}


def prov(r):
    p = r.get("provider") or {}
    return str(p.get("id")), str(p.get("name"))


def kinds(title):
    return [k for k, pat in KINDS.items() if re.search(pat, title or "")] or ["기타"]


def ts(v):
    return dt.datetime.fromtimestamp(v, KST).strftime("%m-%d %H:%M") if isinstance(v, (int, float)) else None


def summarize(label, data):
    if "_http" in data or "_error" in data:
        print("TV_LIST=" + json.dumps({"req": label, **data}, ensure_ascii=False), flush=True)
        return []
    d = data.get("data") or {}
    rows = d.get("items") or []
    pc = collections.Counter(prov(r) for r in rows)
    us = sum(1 for r in rows if any(US_SYM.match(str((s or {}).get("symbol", ""))) for s in r.get("relatedSymbols") or []))
    kc = collections.Counter(k for r in rows for k in kinds(r.get("title")))
    keys = collections.Counter(k for r in rows for k in r.keys())
    print("TV_LIST=" + json.dumps({
        "req": label, "count": len(rows), "total_available": d.get("total_available"), "data_fields": list(d.keys()),
        "item_fields": dict(keys), "us_symbol_items": us,
        "providers": [{"id": i, "name": n, "count": c} for (i, n), c in pc.most_common()],
        "kinds": dict(kc.most_common()),
        "newest": ts(max((r.get("published") or 0) for r in rows)) if rows else None,
        "oldest": ts(min((r.get("published") or 9e12) for r in rows)) if rows else None,
        "sample_item": rows[0] if rows else None,
    }, ensure_ascii=False)[:6000], flush=True)
    for r in rows[:200]:
        print("TV_TITLE=" + json.dumps({"req": label, "t": ts(r.get("published")), "prov": prov(r)[1],
              "sym": [s.get("symbol") for s in (r.get("relatedSymbols") or [])][:4], "urg": r.get("urgency"),
              "perm": r.get("permission"), "pay": r.get("paywall"), "kind": kinds(r.get("title")),
              "title": r.get("title")}, ensure_ascii=False), flush=True)
    return rows



def brief(label, data):
    if "_http" in data or "_error" in data:
        print("TV_B=" + json.dumps({"req": label, **data}, ensure_ascii=False), flush=True); return []
    d = data.get("data") or {}
    rows = d.get("items") or []
    pc = collections.Counter(prov(r) for r in rows)
    us = sum(1 for r in rows if any(US_SYM.match(str((s or {}).get("symbol", ""))) for s in r.get("relatedSymbols") or []))
    print("TV_B=" + json.dumps({"req": label, "count": len(rows), "total_available": d.get("total_available"),
          "has_more": d.get("has_more"), "us_symbol_items": us,
          "providers": [{"id": i, "name": n, "count": c} for (i, n), c in pc.most_common()],
          "kinds": dict(collections.Counter(k for r in rows for k in kinds(r.get("title"))).most_common()),
          "newest": ts(max((r.get("published") or 0) for r in rows)) if rows else None,
          "oldest": ts(min((r.get("published") or 9e12) for r in rows)) if rows else None}, ensure_ascii=False), flush=True)
    return rows

big = []
for label, path, params in [
    ("stock_us_ko_nolimit", "/stock", {"lang": "ko", "market_country": "US"}),
    ("economic_ko_nolimit", "/economic", {"lang": "ko"}),
    ("plain_ko_200", "", {"lang": "ko", "limit": 200}),
    ("plain_ko_us_200", "", {"lang": "ko", "market_country": "US", "limit": 200}),
    ("plain_ko_paginate_200", "", {"lang": "ko", "paginate": "true", "limit": 200}),
    ("hankyung_ko", "", {"lang": "ko", "provider": "hankyung", "paginate": "true", "limit": 100}),
]:
    rows = brief(label, get(path, params))
    if len(rows) > len(big):
        big = rows
for r in big[:200]:
    print("TV_T=" + json.dumps({"t": ts(r.get("published")), "prov": prov(r)[0], "perm": r.get("permission"), "pay": r.get("paywall"),
          "sym": [s.get("symbol") for s in (r.get("relatedSymbols") or [])][:4], "kind": kinds(r.get("title")), "title": r.get("title")}, ensure_ascii=False), flush=True)

def sizes(x, depth=0):
    if depth > 2 or not isinstance(x, dict):
        return {}
    return {k: (len(z) if isinstance(z, (str, list)) else sizes(z, depth + 1) if isinstance(z, dict) else z) for k, z in x.items()}
src_rows = big
if not src_rows:
    src_rows = (get("", {"symbol": "NASDAQ:NVDA", "lang": "ko", "paginate": "true", "limit": 50}).get("data") or {}).get("items") or []
seen = set()
for r in src_rows:
    pid = prov(r)[0]
    if pid in seen or len(seen) >= 4:
        continue
    seen.add(pid)
    d = get("/" + urllib.parse.quote(str(r.get("id")), safe=""), {"lang": "ko"})
    v = d.get("data") or {}
    body = json.dumps(v.get("astDescription") or v.get("description") or v.get("shortDescription") or "", ensure_ascii=False)
    print("TV_DETAIL=" + json.dumps({"provider": pid, "title": r.get("title"), "http": d.get("_http"), "body_err": d.get("_body"),
          "fields": sizes(v), "body_head": body[:500]}, ensure_ascii=False), flush=True)
print("NO_AI_NO_PRODUCTION_WRITE=1", flush=True)
