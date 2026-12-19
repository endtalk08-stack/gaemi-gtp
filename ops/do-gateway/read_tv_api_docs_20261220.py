"""Read-only: TradingView API public docs (OpenAPI) seen from the server, plus the plan/limit
headers of one ordinary quote call (header values only, never the key). No state writes."""
import json, re, sys, urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")

URLS = ["https://api.tradingviewapi.com/openapi.json", "https://api.tradingviewapi.com/api/openapi.json",
        "https://api.tradingviewapi.com/docs", "https://tvapis.com/openapi.json", "https://tvapis.com/docs",
        "https://docs.tvapis.com", "https://tvapis.com"]


def get(u, headers=None):
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "gaemiGTP-news/1.0", **(headers or {})})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read(3_000_000).decode("utf-8", "replace")
    except Exception as e:
        return getattr(e, "code", type(e).__name__), dict(getattr(e, "headers", None) or {}), ""


found = False
for u in URLS:
    code, _, body = get(u)
    print("==", u, code, len(body))
    if not body:
        continue
    try:
        spec = json.loads(body)
    except Exception:
        print("links", sorted(set(re.findall(r'(?:href|src)="([^"]*(?:doc|openapi|swagger|reference|api)[^"]*)"', body)))[:25])
        for w in ("technical", "option", "기술", "옵션"):
            for m in list(re.finditer(w, body, re.I))[:3]:
                print("ctx", w, "|", re.sub(r"<[^>]+>|\s+", " ", body[max(0, m.start() - 150):m.end() + 150]))
        continue
    found = True
    for path, ops in (spec.get("paths") or {}).items():
        for m, op in ops.items():
            if isinstance(op, dict):
                params = ",".join(p.get("name", "") for p in op.get("parameters") or [] if isinstance(p, dict))
                print(m.upper(), path, "|", (op.get("summary") or "")[:80], "|",
                      (op.get("description") or "").replace("\n", " ")[:200], "| params:", params[:150])
    break
print("openapi_found", found)

try:
    from backend.tv_news_collect import api_key
    code, hdr, _ = get("https://api.tradingviewapi.com/api/quote/NASDAQ:AAPL", {"Authorization": "Bearer " + api_key()})
    print("quote_status", code)
    for k, v in hdr.items():
        if re.search(r"limit|quota|plan|tier|remaining|usage|reset", k, re.I):
            print("header", k, "=", v)
except Exception as e:
    print("quote_error", type(e).__name__)
