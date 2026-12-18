"""Read-only: compare the site's US change_pct with prior regular closes.

No writes, no restarts, no new subscriptions. Reads the site's own HTTP and
WebSocket output, Kiwoom read-only quote TRs (usa20100, usa20590) and the
Yahoo daily chart for an independent prior regular close.
"""
import asyncio, datetime as dt, json, ssl, sys, time, urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")

SYMBOLS = ["QQQ", "SPY", "DIA", "SOXX", "XLK", "XLF", "XLE", "NVDA", "AAPL", "MSFT", "TSLA", "MU", "JPM"]
ctx = ssl._create_unverified_context()


def emit(k, v):
    print(k + "=" + json.dumps(v, ensure_ascii=False), flush=True)


def keep(x):
    return {k: x.get(k) for k in ("symbol", "exchange", "price", "change_pct", "kiwoom_change_pct",
                                  "change_basis", "reference_close_date", "reference_close_session",
                                  "market_session", "source", "stale", "received_at_ms") if k in x}


def http_json(path, timeout=30):
    req = urllib.request.Request("https://127.0.0.1" + path, headers={"Host": "quotes.gaemigtp.com"})
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as r:
        return json.load(r)


emit("NOW_UTC", dt.datetime.now(dt.timezone.utc).isoformat())
exchanges = {}
for label, path in (("MARKET_ETFS_HTTP", "/market/us-etf-quotes"),
                    ("INDUSTRY_ETFS_HTTP", "/market/us-industry-etf-quotes")):
    try:
        rows = http_json(path).get("items", [])
        emit(label, [keep(x) for x in rows if x.get("symbol") in SYMBOLS])
    except Exception as e:
        emit(label + "_ERROR", type(e).__name__)
try:
    emit("SOX_INDICATOR_HTTP", http_json("/market/us-etf-quotes?indicator=sox"))
except Exception as e:
    emit("SOX_INDICATOR_HTTP_ERROR", type(e).__name__)
try:
    data = http_json("/market/us-industries?include_stocks=1&view=heatmap", timeout=40)
    heads, stocks = [], []
    for s in data.get("items", []):
        heads.append({k: s.get(k) for k in ("key", "name", "etf", "etf_symbol", "change_pct")})
        for x in (s.get("featured_stocks") or []) + (s.get("stocks") or []):
            if x.get("symbol") in SYMBOLS:
                stocks.append(dict(keep(x), sector=s.get("key")))
    emit("HEATMAP_HEADS", heads)
    emit("HEATMAP_STOCKS", stocks)
except Exception as e:
    emit("HEATMAP_ERROR", type(e).__name__)


async def probe():
    import websockets
    latest = {}
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes", host="127.0.0.1", port=443,
                                  ssl=ctx, origin="https://gaemigtp-main.pages.dev", open_timeout=8,
                                  close_timeout=2, max_size=4000000) as ws:
        end = time.monotonic() + 15
        while time.monotonic() < end:
            try:
                m = json.loads(await asyncio.wait_for(ws.recv(), timeout=max(.1, end - time.monotonic())))
            except asyncio.TimeoutError:
                break
            rows = [m.get("quote")] if m.get("type") == "quote" else m.get("items") or []
            for x in rows:
                if isinstance(x, dict) and x.get("symbol") in SYMBOLS:
                    latest[(m.get("type"), x["symbol"])] = keep(x)
    return latest


try:
    latest = asyncio.run(probe())
    emit("WS", [dict(v, channel=k[0]) for k, v in sorted(latest.items())])
    for (_, sym), v in latest.items():
        if v.get("exchange") in ("NY", "ND", "NA"):
            exchanges[sym] = v["exchange"]
except Exception as e:
    emit("WS_ERROR", type(e).__name__)


def yahoo(sym):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + sym + "?range=10d&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.load(r)["chart"]["result"][0]
    meta = d.get("meta", {})
    ny = dt.timezone(dt.timedelta(hours=-5))
    closes = [(dt.datetime.fromtimestamp(t, ny).date().isoformat(), c)
              for t, c in zip(d.get("timestamp", []), d["indicators"]["quote"][0].get("close", []))]
    return {"price": meta.get("regularMarketPrice"), "chartPreviousClose": meta.get("chartPreviousClose"),
            "previousClose": meta.get("previousClose"), "regularMarketTime": meta.get("regularMarketTime"),
            "daily_closes": closes[-4:]}


for sym in SYMBOLS:
    try:
        emit("YAHOO", dict(symbol=sym, **yahoo(sym)))
    except Exception as e:
        emit("YAHOO_ERROR", {"symbol": sym, "error": type(e).__name__})

try:
    from backend.providers.kiwoom_us_quotes import (credentials_configured, issue_access_token,
                                                    _market_request, wait_for_us_read_slot)
    emit("KIWOOM_CREDENTIALS", credentials_configured())
    token = issue_access_token()
    for sym in SYMBOLS:
        candidates = [exchanges[sym]] if sym in exchanges else ["ND", "NY", "NA"]
        for ex in candidates:
            try:
                wait_for_us_read_slot()
                q = _market_request("usa20100", {"stex_tp": ex, "stk_cd": sym}, token)
                if not q.get("cur_prc"):
                    continue
                emit("KIWOOM_NOW", {"symbol": sym, "exchange": ex, "cur_prc": q.get("cur_prc"),
                                    "flu_rt": q.get("flu_rt"), "base_close_pric": q.get("base_close_pric"),
                                    "pred_pre": q.get("pred_pre")})
                for base in ("20261216", "20261217", "20261218"):
                    wait_for_us_read_slot()
                    d = _market_request("usa20590", {"stex_tp": ex, "stk_cd": sym, "base_dt": base}, token)
                    rows = [{k: r.get(k) for k in ("dt", "cur_prc", "flu_rt", "pred_pre")}
                            for r in (d.get("result_list") or [])[:4] if isinstance(r, dict)]
                    emit("KIWOOM_DAILY", {"symbol": sym, "exchange": ex, "base_dt": base, "rows": rows})
                break
            except Exception as e:
                emit("KIWOOM_ERROR", {"symbol": sym, "exchange": ex,
                                      "error": type(e).__name__ + ":" + str(e)[:80]})
except Exception as e:
    emit("KIWOOM_SETUP_ERROR", type(e).__name__ + ":" + str(e)[:80])
