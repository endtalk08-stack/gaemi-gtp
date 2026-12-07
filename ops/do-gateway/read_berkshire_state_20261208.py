#!/usr/bin/env python3
"""Read-only (owner 2026-12-08): is Berkshire B (BRKB) live on the quote service, and do the server files match the repo?
Opens nothing at Kiwoom; only reads local files and the existing local quote websocket."""
import asyncio, hashlib, json, os, ssl, time
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")


def emit(key, data):
    print("B| " + key + "=" + json.dumps(data, ensure_ascii=False), flush=True)


for rel in ("backend/kiwoom_us_live_prices.py", "backend/kiwoom_probe.py"):
    p = APP / rel
    raw = p.read_bytes() if p.exists() else b""
    emit("FILE", {"path": rel, "exists": p.exists(), "size": p.stat().st_size if p.exists() else None,
                  "git_blob_sha1": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\\0" + raw).hexdigest() if p.exists() else None,
                  "sha256": hashlib.sha256(raw).hexdigest() if p.exists() else None,
                  "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(p.stat().st_mtime)) if p.exists() else None})
found = []
for root in (APP / "backend", Path("/var/lib/gaemigtp-news"), Path("/opt/gaemigtp-news")):
    try:
        for p in root.rglob("*"):
            n = p.name.lower()
            if p.is_file() and ("kiwoom_probe" in n or "backup" in n and "kiwoom" in n) and "pycache" not in str(p):
                found.append({"path": str(p), "size": p.stat().st_size,
                              "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(p.stat().st_mtime))})
    except OSError:
        pass
emit("PROBE_FILES_AND_BACKUPS", found[:30])

ctx = ssl._create_unverified_context()


def selected(row):
    return str(row.get("symbol", "")).upper().startswith("BRK")


async def watch():
    import websockets
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes", host="127.0.0.1", port=443, ssl=ctx,
                                  origin="https://gaemigtp-main.pages.dev", open_timeout=8, close_timeout=2,
                                  max_size=4000000) as ws:
        end = time.monotonic() + 20
        types, brk, others = {}, [], {}
        while time.monotonic() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(.1, end - time.monotonic()))
            except asyncio.TimeoutError:
                break
            data = json.loads(raw)
            kind = data.get("type")
            types[kind] = types.get(kind, 0) + 1
            for x in data.get("items", []) or []:
                if selected(x):
                    brk.append({"type": kind, "symbol": x.get("symbol"), "price": x.get("price"),
                                "received_at_ms": x.get("received_at_ms"), "stale": x.get("stale"), "source": x.get("source")})
                elif x.get("symbol") in ("JPM", "BAC", "V", "MA"):
                    others[x.get("symbol")] = x.get("received_at_ms")
        emit("WS_MESSAGE_TYPES", types)
        emit("WS_BRK_ROWS", brk[:6])
        emit("WS_BRK_ROW_COUNT", len(brk))
        emit("WS_OTHER_FINANCE_LAST_RECEIVED", others)
        emit("NOW_MS", int(time.time() * 1000))

try:
    asyncio.run(watch())
except Exception as exc:
    emit("WS_ERROR", type(exc).__name__ + ": " + str(exc)[:200])
