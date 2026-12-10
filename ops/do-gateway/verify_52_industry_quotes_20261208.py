"""Read-only production check for the US quote board after a quote-service change."""
import asyncio
import json
import math
import ssl
import time
import urllib.request

expected = set("""NVDA MU SNDK AMD AVGO INTC TSM MRVL ASML LRCX AMAT SKHY
ANT AAPL MSFT PANW CRWD ORCL CSCO PLTR LLY GILD MRNA UNH
MSTR COIN HOOD IREN GEV LNG XOM CVX SPCX META GOOGL APP
JPM V BRKB MA WMT COST KO PEP BE UBER CAT VRT TSLA AMZN HD BKNG""".split())
ctx = ssl._create_unverified_context()
def emit(key, value):
    print(key + "=" + json.dumps(value, ensure_ascii=False), flush=True)
def valid_change(row):
    value = row.get("change_pct")
    return type(value) in (int, float) and math.isfinite(value)
def valid_price(row):
    value = row.get("price")
    return type(value) in (int, float) and math.isfinite(value) and value > 0
def summarize(rows):
    rows = [row for row in rows if isinstance(row, dict)]
    now_ms = int(time.time() * 1000)
    return {
        "count": len(rows),
        "priced": sum(valid_price(row) for row in rows),
        "with_change": sum(valid_change(row) for row in rows),
        "stale": sum(row.get("stale") is True for row in rows),
        "no_price": sorted(row.get("symbol", "?") for row in rows if not valid_price(row)),
        "no_change": sorted(row.get("symbol", "?") for row in rows if not valid_change(row)),
        "stale_symbols": sorted(row.get("symbol", "?") for row in rows if row.get("stale") is True),
        "max_quote_age_seconds": max(
            [round((now_ms - row["received_at_ms"]) / 1000, 1)
             for row in rows if type(row.get("received_at_ms")) is int] or [None]
        ),
        "sessions": sorted({str(row.get("market_session")) for row in rows if row.get("market_session")}),
    }
def http_json(path, timeout=25):
    req = urllib.request.Request(
        "https://127.0.0.1" + path,
        headers={"Host": "quotes.gaemigtp.com"},
    )
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as response:
        return json.load(response)

for label, path in (
    ("TOP20_HTTP", "/market/trading-value?market=us"),
    ("MARKET_ETFS_HTTP", "/market/us-etf-quotes"),
    ("INDUSTRY_ETFS_HTTP", "/market/us-industry-etf-quotes"),
):
    try:
        data = http_json(path)
        emit(label, summarize(data.get("items", [])))
    except Exception as exc:
        emit(label + "_ERROR", type(exc).__name__)

def emit_featured(label):
    try:
        data = http_json("/market/us-industries?include_stocks=1&view=heatmap", timeout=35)
        rows = {
            row["symbol"]: row
            for sector in data.get("items", [])
            for row in sector.get("featured_stocks", [])
            if row.get("symbol") in expected
        }
        emit(label, {
            "count": len(rows),
            "missing": sorted(expected - rows.keys()),
            "priced": sorted(symbol for symbol, row in rows.items() if valid_price(row)),
            "with_change": sorted(symbol for symbol, row in rows.items() if valid_change(row)),
            "no_change": sorted(symbol for symbol, row in rows.items() if not valid_change(row)),
            "stale": sorted(symbol for symbol, row in rows.items() if row.get("stale") is True),
        })
    except Exception as exc:
        emit(label + "_ERROR", type(exc).__name__)

emit_featured("FEATURED_BEFORE_STREAM")
async def probe():
    import websockets
    latest = {"QQQ": None, "TOP20": {}, "INDUSTRY": {}, "MARKET_ETFS": {}}
    async with websockets.connect(
        "wss://quotes.gaemigtp.com/ws/us-live-quotes",
        host="127.0.0.1", port=443, ssl=ctx, origin="https://gaemigtp-main.pages.dev",
        open_timeout=8, close_timeout=2, max_size=2000000,
    ) as ws:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                message = json.loads(await asyncio.wait_for(
                    ws.recv(), timeout=max(0.1, deadline - time.monotonic())
                ))
            except asyncio.TimeoutError:
                break
            kind = message.get("type")
            if kind == "quote":
                latest["QQQ"] = message.get("quote")
            elif kind == "quotes":
                for row in message.get("items", []):
                    if row.get("symbol"):
                        latest["TOP20"][row["symbol"]] = row
            elif kind == "industry-quotes":
                for row in message.get("items", []):
                    if row.get("symbol"):
                        latest["INDUSTRY"][row["symbol"]] = row
            elif kind == "market-etf-quotes":
                for row in message.get("items", []):
                    if row.get("symbol"):
                        latest["MARKET_ETFS"][row["symbol"]] = row
    emit("QQQ_WS", summarize([latest["QQQ"]] if latest["QQQ"] else []))
    emit("TOP20_WS", summarize(list(latest["TOP20"].values())))
    emit("INDUSTRY_WS", {
        **summarize(list(latest["INDUSTRY"].values())),
        "expected_missing": sorted(expected - latest["INDUSTRY"].keys()),
        "expected_no_change": sorted(
            symbol for symbol in expected
            if symbol in latest["INDUSTRY"] and not valid_change(latest["INDUSTRY"][symbol])
        ),
    })
    emit("MARKET_ETFS_WS", summarize(list(latest["MARKET_ETFS"].values())))
try:
    asyncio.run(probe())
except Exception as exc:
    emit("WEBSOCKET_ERROR", type(exc).__name__)
emit_featured("FEATURED_AFTER_STREAM")
try:
    data = json.loads(urllib.request.urlopen(
        urllib.request.Request(
            "https://127.0.0.1/market/trading-value?market=us",
            headers={"Host": "quotes.gaemigtp.com"},
        ), context=ctx, timeout=20
    ).read())
    emit("TOP20_FINAL", summarize(data.get("items", [])))
except Exception as exc:
    emit("TOP20_FINAL_ERROR", type(exc).__name__)
