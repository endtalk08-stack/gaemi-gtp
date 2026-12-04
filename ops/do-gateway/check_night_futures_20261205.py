"""Read-only: current night futures snapshot and feed log lines on the quote server."""
import json, subprocess, time, urllib.request
for url in ("http://127.0.0.1:8787/market/night-futures", ):
    pass
print("now", time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()))
code = r'''
import sys; sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kis_night_futures_feed as f
print("LAST", f.load_last_quote())
print("CODE", f.front_month_code())
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", code], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=60)
print(r.stdout[-2000:], r.stderr[-1500:])
r = subprocess.run(["journalctl", "-u", "gaemigtp-kiwoom-us-top20-api.service", "--since", "-3h", "--no-pager", "-o", "cat"], capture_output=True, text=True)
lines = [l for l in r.stdout.splitlines() if "night" in l.lower() or "kis" in l.lower()]
print("JOURNAL lines", len(r.stdout.splitlines()), "night/kis", len(lines))
print("\n".join(lines[-30:]))
