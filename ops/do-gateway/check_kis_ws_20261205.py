"""Read-only (owner approved reading the KIS key): subscribe to KIS night futures for 45 s and print what arrives."""
import os, subprocess, sys
env = {}
for p in ("/var/lib/gaemigtp-news/kis.env", "/etc/gaemigtp/news-worker.env"):
    try:
        for line in open(p, encoding="utf-8"):
            if "=" in line and line.split("=", 1)[0].strip() in ("KIS_APP_KEY", "KIS_APP_SECRET"):
                k, v = line.split("=", 1); env[k.strip()] = v.strip().strip('"')
        print("read", p, "ok")
    except Exception as e:
        print("read", p, type(e).__name__)
if len(env) < 2:
    print("NO_KIS_KEYS"); sys.exit(0)
CODE = r'''
import asyncio, json, os, time
from backend import kis_night_futures_feed as f
async def main():
    try:
        from websockets.asyncio.client import connect
    except ImportError:
        from websockets.client import connect
    key = f.get_approval_key(os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"])
    target = f.front_month_code()
    print("target", target)
    counts = {}
    async with connect(f.WS_URL, ping_interval=None, open_timeout=15) as ws:
        await ws.send(f.subscription_message(key, f.TRADES_TR_ID, target))
        await ws.send(f.subscription_message(key, f.QUOTE_TR_ID, target))
        end = time.time() + 45
        while time.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - time.time()))
            except asyncio.TimeoutError:
                break
            if raw.startswith("{"):
                print("JSON", raw[:300])
                continue
            parts = raw.split("|", 3)
            tr = parts[1] if len(parts) > 1 else "?"
            counts[tr] = counts.get(tr, 0) + 1
            if counts[tr] <= 2:
                print("FRAME", parts[0], tr, parts[2] if len(parts) > 2 else "", (parts[3] if len(parts) > 3 else "")[:120])
    print("counts", counts)
asyncio.run(main())
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app",
                   env=dict(os.environ, **env), capture_output=True, text=True, timeout=110)
print(r.stdout[-5000:]); print(r.stderr[-1500:])
