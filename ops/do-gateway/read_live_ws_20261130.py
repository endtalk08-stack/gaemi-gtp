"""Read-only: listen 15 s to the local Kiwoom live-quote websocket and print a few symbols."""
import base64, json, os, socket, ssl, struct, time, datetime as dt
raw = socket.create_connection(("127.0.0.1", 443), timeout=10)
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
s = ctx.wrap_socket(raw, server_hostname="quotes.gaemigtp.com")
key = base64.b64encode(os.urandom(16)).decode()
s.sendall(("GET /ws/us-live-quotes HTTP/1.1\r\nHost: quotes.gaemigtp.com\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nOrigin: https://gaemigtp.com\r\n\r\n" % key).encode())
head = b""
while b"\r\n\r\n" not in head:
    head += s.recv(1)
print("HANDSHAKE", head.split(b"\r\n")[0].decode())
buf, seen, msgs, end = b"", {}, 0, time.time() + 15
s.settimeout(2)
def frames():
    global buf
    while len(buf) >= 2:
        b1, b2 = buf[0], buf[1]; ln = b2 & 0x7F; i = 2
        if ln == 126:
            if len(buf) < 4: return
            ln = struct.unpack(">H", buf[2:4])[0]; i = 4
        elif ln == 127:
            if len(buf) < 10: return
            ln = struct.unpack(">Q", buf[2:10])[0]; i = 10
        if len(buf) < i + ln: return
        payload, buf = buf[i:i+ln], buf[i+ln:]
        yield b1 & 0x0F, payload
while time.time() < end:
    try:
        chunk = s.recv(65536)
        if not chunk: break
        buf += chunk
    except (socket.timeout, ssl.SSLError):
        continue
    for op, p in list(frames()):
        if op != 1: continue
        msgs += 1
        try: d = json.loads(p)
        except Exception: continue
        if msgs <= 2: print("MSG", json.dumps(d)[:300])
        items = d if isinstance(d, list) else (d.get("items") or d.get("quotes") or ([d] if d.get("symbol") else []))
        for q in items:
            if isinstance(q, dict) and q.get("symbol"):
                seen[q["symbol"]] = (q.get("price"), q.get("change_pct"), q.get("reference_close_date"), q.get("stale"),
                                     dt.datetime.fromtimestamp((q.get("received_at_ms") or 0) / 1000, dt.timezone.utc).strftime("%H:%M:%S"))
print("MESSAGES", msgs, "SYMBOLS", len(seen))
for sym in ["NVDA", "AVGO", "TSM", "AAPL", "MSFT", "TSLA", "QQQ", "MU", "XLK"]:
    print("Q", sym, seen.get(sym))
