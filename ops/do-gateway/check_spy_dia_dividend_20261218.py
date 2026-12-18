"""Read-only: Yahoo dividend events for SPY and DIA around 2026-12-18."""
import datetime as dt, json, urllib.request
for sym in ("SPY", "DIA", "QQQ"):
    try:
        url = ("https://query1.finance.yahoo.com/v8/finance/chart/" + sym
               + "?range=1mo&interval=1d&events=div")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r)["chart"]["result"][0]
        divs = (d.get("events") or {}).get("dividends") or {}
        out = [{"date": dt.datetime.fromtimestamp(v["date"], dt.timezone.utc).date().isoformat(),
                "amount": v.get("amount")} for v in divs.values()]
        print("DIV_" + sym + "=" + json.dumps(out), flush=True)
    except Exception as e:
        print("DIV_" + sym + "_ERROR=" + type(e).__name__, flush=True)
