"""Read-only deployment verification for the approved US quote recovery."""
import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request
import ssl
import socket
import http.client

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
    for unit in ("gaemigtp-kiwoom-us-top20-api.service", "gaemigtp-kiwoom-us-top20-https.service"):
        result = subprocess.run(["systemctl", "show", unit, "--property=ActiveState,SubState,MainPID,ExecMainStartTimestamp"],
                                capture_output=True, text=True, timeout=10, check=True)
        emit("SERVICE", {"unit": unit, "state": result.stdout.strip().splitlines()})
    for base in ("http://127.0.0.1:8765", "https://quotes.gaemigtp.com"):
        for route in ("/health", "/market/trading-value?market=us", "/market/us-industry-etf-quotes", "/market/us-etf-quotes"):
            try:
                with urllib.request.urlopen(urllib.request.Request(base + route, headers={"User-Agent": "gaemiGTP-recovery-verifier/1.0", "Origin": "https://gaemigtp-main.pages.dev"}), timeout=18) as response:
                    data = json.load(response)
                    rows = data.get("items", [])
                    emit("HTTP", {"base": base, "route": route, "status": response.status,
                                  "ok": data.get("ok"), "count": len(rows),
                                  "rows": [{k: r.get(k) for k in FIELDS if k in r} for r in rows[:3]]})
            except Exception as exc:
                emit("HTTP_ERROR", {"base": base, "route": route, "error": type(exc).__name__, "status": getattr(exc, "code", None)})
    # Validate the loopback TLS listener with the exact configured certificate.
    # Hostname and certificate checks remain enabled; no global trust changes.
    class OriginConnection(http.client.HTTPSConnection):
        def connect(self):
            raw = socket.create_connection(("127.0.0.1", 443), timeout=25)
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
    context = ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    for route in ("/health", "/market/us-industry-etf-quotes", "/market/us-etf-quotes"):
        connection = OriginConnection("quotes.gaemigtp.com", timeout=25, context=context)
        try:
            connection.request("GET", route, headers={"Origin": "https://gaemigtp-main.pages.dev"})
            response = connection.getresponse()
            data = json.loads(response.read())
            rows = data.get("items", [])
            emit("ORIGIN_TLS", {"route": route, "status": response.status,
                                "ok": data.get("ok"), "count": len(rows),
                                "rows": [{k: r.get(k) for k in FIELDS if k in r} for r in rows[:3]]})
        except Exception as exc:
            emit("ORIGIN_TLS_ERROR", {"route": route, "error": type(exc).__name__})
        finally:
            connection.close()
    import sys
    sys.path.insert(0, str(APP))
    from backend.us_quote_change import _lookup, _target
    from datetime import datetime, timezone
    target, exact = _target(datetime.now(timezone.utc))
    emit("DIA_BASELINE", {"target": target.isoformat(), "exact": exact,
                          "result": _lookup("DIA", "NY", target, exact)})
    asyncio.run(socket_check())
    with urllib.request.urlopen(urllib.request.Request(
            "https://quotes.gaemigtp.com/market/us-etf-quotes",
            headers={"User-Agent": "gaemiGTP-recovery-verifier/1.0",
                     "Origin": "https://gaemigtp-main.pages.dev"}), timeout=20) as response:
        data = json.load(response)
        emit("ETF_FINAL", {"status": response.status, "ok": data.get("ok"),
                            "rows": [{k: row.get(k) for k in FIELDS if k in row}
                                     for row in data.get("items", [])]})
    cache = json.loads(Path("/var/lib/gaemigtp-news/us-regular-last-verified.json").read_text())
    emit("HELD_CACHE", {"day": cache.get("day"), "count": len(cache.get("items", {})),
                        "rows": [{k: row.get(k) for k in (*FIELDS, "record_day", "extended") if k in row}
                                 for name, row in cache.get("items", {}).items() if name in ("QQQ", "SPY", "DIA", "XLK")]})

async def socket_check():
    try:
        try:
            from websockets.asyncio.client import connect
        except ImportError:
            from websockets.client import connect
        async with connect("wss://quotes.gaemigtp.com/ws/us-live-quotes",
                           origin="https://gaemigtp-main.pages.dev", open_timeout=10,
                           close_timeout=2, max_size=262144) as ws:
            seen, latest, updates = set(), {}, {}
            loop = asyncio.get_running_loop()
            deadline = loop.time() + 15
            while loop.time() < deadline:
                try:
                    message = json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.1, deadline - loop.time())))
                except asyncio.TimeoutError:
                    break
                kind = message.get("type")
                updates[kind] = updates.get(kind, 0) + 1
                rows = message.get("items", [])
                if isinstance(message.get("quote"), dict):
                    rows = [message["quote"]]
                sample = {"type": kind, "count": len(rows),
                          "rows": [{k: r.get(k) for k in FIELDS if k in r} for r in rows[:3]]}
                latest[kind] = sample
                if kind not in seen:
                    seen.add(kind)
                    emit("WS", sample)
            for kind, sample in latest.items():
                emit("WS_FINAL", {**sample, "messages": updates[kind]})
    except Exception as exc:
        emit("WS_ERROR", {"error": type(exc).__name__})

if __name__ == "__main__":
    main()
