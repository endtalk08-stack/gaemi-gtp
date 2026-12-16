"""Read-only check after PR #816: saved featured market caps and the live quote socket."""
import asyncio, json, ssl, time, urllib.request
from pathlib import Path
ctx = ssl._create_unverified_context()
def emit(key, data):
    print(key + "=" + json.dumps(data, ensure_ascii=False), flush=True)
path = Path("/var/lib/gaemigtp-news/us-industry-featured-caps.json")
try:
    saved = json.loads(path.read_text(encoding="utf-8"))
    caps = saved.get("caps") or {}
    emit("CAPS_FILE", {"day": saved.get("day"), "saved_at": saved.get("saved_at"),
                       "count": len(caps), "done": len(saved.get("done") or []),
                       "caps_bn": {k: round(v / 1e9, 1) for k, v in sorted(caps.items())}})
except Exception as exc:
    emit("CAPS_FILE", {"error": type(exc).__name__})
try:
    req = urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",
                                 headers={"Host": "quotes.gaemigtp.com"})
    with urllib.request.urlopen(req, context=ctx, timeout=30) as r:
        data = json.load(r)
    featured = [s for row in data.get("items", []) for s in row.get("featured_stocks", [])]
    emit("MAP", {"ok": data.get("ok"), "featured": len(featured),
                 "with_cap": sum(1 for s in featured if (s.get("market_cap_usd") or 0) > 0),
                 "missing_cap": sorted(s.get("symbol") for s in featured if not (s.get("market_cap_usd") or 0) > 0),
                 "with_change": sum(1 for s in featured if s.get("change_pct") is not None)})
except Exception as exc:
    emit("MAP", {"error": type(exc).__name__})
async def live():
    import websockets
    counts = {}
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes", host="127.0.0.1", port=443,
                                  ssl=ctx, origin="https://gaemigtp-main.pages.dev",
                                  open_timeout=8, close_timeout=2, max_size=2000000) as ws:
        end = time.monotonic() + 12
        while time.monotonic() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(.1, end - time.monotonic()))
            except asyncio.TimeoutError:
                break
            msg = json.loads(raw)
            key = str(msg.get("type"))
            counts[key] = counts.get(key, 0) + len(msg.get("items") or [None])
    emit("LIVE", counts)
try:
    asyncio.run(live())
except Exception as exc:
    emit("LIVE", {"error": type(exc).__name__})
