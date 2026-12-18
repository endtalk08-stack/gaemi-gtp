"""Read-only: after PR #870, compare site change_pct with Yahoo regular-close math and list blank percentages.

No writes, no restarts. Reads the site's own HTTP/WebSocket output and the Yahoo daily chart.
"""
import asyncio, datetime as dt, json, ssl, sys, time, urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")

CHECK = ["QQQ", "SPY", "DIA", "SOXX", "XLK", "XLF", "XLE", "NVDA", "AAPL", "MSFT", "TSLA", "MU", "JPM"]
ctx = ssl._create_unverified_context()


def emit(k, v):
    print(k + "=" + json.dumps(v, ensure_ascii=False), flush=True)


def keep(x):
    return {k: x.get(k) for k in ("symbol", "price", "change_pct", "kiwoom_change_pct",
                                  "reference_close_date", "market_session", "source", "stale") if k in x}


def http_json(path, timeout=40):
    req = urllib.request.Request("https://127.0.0.1" + path, headers={"Host": "quotes.gaemigtp.com"})
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as r:
        return json.load(r)


time.sleep(45)
emit("NOW_UTC", dt.datetime.now(dt.timezone.utc).isoformat())
seen = {}
blank = {}
for label, path in (("MARKET_ETFS", "/market/us-etf-quotes"),
                    ("INDUSTRY_ETFS", "/market/us-industry-etf-quotes")):
    try:
        rows = http_json(path).get("items", [])
        emit(label + "_COUNT", len(rows))
        for x in rows:
            seen.setdefault(x.get("symbol"), keep(x))
            if x.get("change_pct") is None:
                blank.setdefault(label, []).append(x.get("symbol"))
    except Exception as e:
        emit(label + "_ERROR", type(e).__name__ + ": " + str(e)[:200])
try:
    data = http_json("/market/us-industries?include_stocks=1&view=heatmap")
    heads, total = [], 0
    for s in data.get("items", []):
        heads.append({k: s.get(k) for k in ("key", "etf", "etf_symbol", "change_pct")})
        if s.get("change_pct") is None:
            blank.setdefault("HEATMAP_HEAD", []).append(s.get("key"))
        for x in (s.get("featured_stocks") or []) + (s.get("stocks") or []):
            total += 1
            seen.setdefault(x.get("symbol"), keep(x))
            if x.get("change_pct") is None:
                blank.setdefault("HEATMAP_STOCK", []).append(x.get("symbol"))
    emit("HEATMAP_HEADS", heads)
    emit("HEATMAP_STOCK_COUNT", total)
except Exception as e:
    emit("HEATMAP_ERROR", type(e).__name__ + ": " + str(e)[:200])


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
                if isinstance(x, dict) and x.get("symbol"):
                    latest[x["symbol"]] = keep(x)
    return latest


try:
    ws = asyncio.run(probe())
    emit("WS_COUNT", len(ws))
    emit("WS_BLANK", sorted(s for s, v in ws.items() if v.get("change_pct") is None))
    emit("WS_CHECK", [ws[s] for s in CHECK if s in ws])
    for s, v in ws.items():
        seen[s] = v
except Exception as e:
    emit("WS_ERROR", type(e).__name__ + ": " + str(e)[:200])

emit("BLANK", blank)


def yahoo_prev_close(sym):
    y = "BRK-B" if sym == "BRKB" else sym
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + y + "?range=10d&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.load(r)["chart"]["result"][0]
    ny = dt.timezone(dt.timedelta(hours=-5))
    closes = [(dt.datetime.fromtimestamp(t, ny).date().isoformat(), c)
              for t, c in zip(d.get("timestamp", []), d["indicators"]["quote"][0].get("close", []))]
    return dict(closes)


rows = []
for sym in CHECK:
    v = seen.get(sym) or {}
    try:
        closes = yahoo_prev_close(sym)
        ref = v.get("reference_close_date")
        close = closes.get(ref) if ref else None
        expect = round((v["price"] / close - 1) * 100, 2) if close and v.get("price") else None
        rows.append(dict(v, yahoo_close=close, expected_pct=expect))
    except Exception as e:
        rows.append(dict(v, yahoo_error=type(e).__name__))
emit("COMPARE", rows)
