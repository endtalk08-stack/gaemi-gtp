import subprocess
CODE = r'''
import json
from backend.us_news_ai_daily import read_previous_items
items = read_previous_items()
print("ITEMS", len(items))
for it in items:
    if it.get("status") != "ok": continue
    print(it.get("symbol"), it.get("change_pct"), "|", it.get("headline_keyword") or it.get("keywords"), "|", (it.get("lines") or [""])[0][:100], "|", it.get("analyzed_at") or it.get("published_at"))
    for s in (it.get("sources") or it.get("articles") or [])[:4]:
        print("    -", (s.get("title") if isinstance(s, dict) else s)[:90])
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=60)
print(r.stdout[-7000:]); print(r.stderr[-1500:])
