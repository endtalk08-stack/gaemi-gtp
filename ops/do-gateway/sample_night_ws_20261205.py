"""Read-only: listen to the public quote WebSocket for 75 s and print night-futures messages."""
import asyncio, json, time
async def main():
    try:
        from websockets.asyncio.client import connect
    except ImportError:
        from websockets.client import connect
    seen = 0
    async with connect("ws://127.0.0.1:8765/ws/us-live-quotes", open_timeout=15, origin="https://gaemigtp.com") as ws:
        end = time.time() + 75
        while time.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=end - time.time())
            except asyncio.TimeoutError:
                break
            try:
                m = json.loads(raw)
            except Exception:
                continue
            if m.get("type") == "night-futures-quote":
                seen += 1
                q = m.get("quote") or {}
                print(time.strftime("%H:%M:%S"), {k: q.get(k) for k in ("status", "connected", "price", "change_pct", "source", "stale", "time", "received_at_ms")})
    print("messages", seen)
import subprocess, sys
if __name__ == "__main__" and "--inner" not in sys.argv:
    r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", __file__, "--inner"], capture_output=True, text=True, timeout=120)
    print(r.stdout[-4000:], r.stderr[-1500:])
else:
    asyncio.run(main())
