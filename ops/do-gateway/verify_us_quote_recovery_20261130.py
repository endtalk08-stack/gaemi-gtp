"""Read-only deployment verification for the approved US quote recovery."""
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request

APP = Path("/opt/gaemigtp-news/app")
PATHS = ("backend/kiwoom_us_top20_api.py", "backend/us_quote_change.py",
         "backend/kiwoom_us_live_prices.py", "backend/providers/kiwoom_us_industries.py")
FIELDS = ("symbol", "price", "change_pct", "received_at_ms", "source",
          "stale", "market_session", "reference_close_date")

def emit(kind, value):
    print(kind + "=" + json.dumps(value, separators=(",", ":")), flush=True)

def main():
    for name in PATHS:
        path = APP / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("unexpected_source_path")
        raw = path.read_bytes()
        emit("FILE", {"path": name, "blob": hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()})
    gateway = Path("/usr/local/sbin/gaemi-do-gateway").read_text()
    emit("GATEWAY_BACKUP", {"before_copy": 'cp -p -- "$target"' in gateway,
                           "backup_directory": "/var/backups/gaemi-gateway" in gateway,
                           "atomic_install": 'mv -f -- "$tmp" "$target"' in gateway})
    for unit in ("gaemigtp-kiwoom-us-top20-api.service", "gaemigtp-kiwoom-us-top20-https.service"):
        result = subprocess.run(["systemctl", "show", unit, "--property=ActiveState,SubState,MainPID,ExecMainStartTimestamp"],
                                capture_output=True, text=True, timeout=10, check=True)
        emit("SERVICE", {"unit": unit, "state": result.stdout.strip().splitlines()})
    for base in ("http://127.0.0.1:8765", "https://quotes.gaemigtp.com"):
        for route in ("/health", "/market/trading-value?market=us", "/market/us-industry-etf-quotes", "/market/us-etf-quotes"):
            try:
                with urllib.request.urlopen(base + route, timeout=18) as response:
                    data = json.load(response)
                    rows = data.get("items", [])
                    emit("HTTP", {"base": base, "route": route, "status": response.status,
                                  "ok": data.get("ok"), "count": len(rows),
                                  "rows": [{k: r.get(k) for k in FIELDS if k in r} for r in rows[:3]]})
            except Exception as exc:
                emit("HTTP_ERROR", {"base": base, "route": route, "error": type(exc).__name__})
    asyncio.run(socket_check())

async def socket_check():
    try:
        try:
            from websockets.asyncio.client import connect
        except ImportError:
            from websockets.client import connect
        async with connect("wss://quotes.gaemigtp.com/ws/us-live-quotes",
                           origin="https://gaemigtp-main.pages.dev", open_timeout=10,
                           close_timeout=2, max_size=262144) as ws:
            seen = set()
            for _ in range(14):
                message = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                kind = message.get("type")
                if kind in seen:
                    continue
                seen.add(kind)
                rows = message.get("items", [])
                if isinstance(message.get("quote"), dict):
                    rows = [message["quote"]]
                emit("WS", {"type": kind, "count": len(rows),
                            "rows": [{k: r.get(k) for k in FIELDS if k in r} for r in rows[:3]]})
                if len(seen) >= 4:
                    break
    except Exception as exc:
        emit("WS_ERROR", {"error": type(exc).__name__})

if __name__ == "__main__":
    main()
