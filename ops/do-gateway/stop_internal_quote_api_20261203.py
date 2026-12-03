"""Owner request: stop the unused internal quote API (127.0.0.1:8765). The service unit is kept,
so it can be started again; the public TLS service is not touched."""
import os, signal, ssl, subprocess, time, json, urllib.request
show = lambda unit: dict(l.split("=", 1) for l in subprocess.run(["systemctl", "show", unit, "-p", "MainPID", "-p", "ActiveState", "-p", "NRestarts"],
                         capture_output=True, text=True).stdout.splitlines() if "=" in l)
before = show("gaemigtp-kiwoom-us-top20-api.service"); print("BEFORE", before)
pid = int(before.get("MainPID") or 0)
cmd = open("/proc/%d/cmdline" % pid, "rb").read().replace(b"\0", b" ").decode() if pid else ""
print("CMD", cmd)
if pid and cmd.strip().endswith("-m backend.kiwoom_us_top20_api") and "--tls" not in cmd:
    os.kill(pid, signal.SIGTERM)
    time.sleep(5)
print("AFTER_API", show("gaemigtp-kiwoom-us-top20-api.service"))
print("AFTER_TLS", show("gaemigtp-kiwoom-us-top20-https.service"))
print("LISTEN_8765", ":8765" in subprocess.run(["ss", "-ltn"], capture_output=True, text=True).stdout)
ctx = ssl._create_unverified_context()
with urllib.request.urlopen("https://127.0.0.1/market/trading-value?market=us", context=ctx, timeout=10) as r:
    data = json.load(r)
print("PUBLIC_TOP20_OK", data.get("ok"), len(data.get("items") or []))
