#!/usr/bin/env python3
"""Read-only probe (owner 2026-12-07): R2 uploader functions + remaining Groq limits (one tiny request)."""
import os, sys, json, urllib.request, urllib.error
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.services import r2_news_uploader as u
print("P| UPLOADER=%s" % [n for n in dir(u) if not n.startswith("__")])
key = os.environ.get("GROQ_API_KEY", "")
print("P| GROQ_KEY_PRESENT=%s" % bool(key))
req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",
    data=json.dumps({"model": "openai/gpt-oss-20b", "max_completion_tokens": 20, "reasoning_effort": "low",
                     "messages": [{"role": "user", "content": "1+1"}]}).encode(),
    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "gaemiGTP-us-news-ai/1.0"})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        for h, v in r.headers.items():
            if h.lower().startswith("x-ratelimit") or h.lower() == "retry-after":
                print("P| HDR %s=%s" % (h, v))
except urllib.error.HTTPError as e:
    print("P| HTTP %s %s" % (e.code, e.read()[:300]))
    for h, v in e.headers.items():
        if h.lower().startswith("x-ratelimit") or h.lower() == "retry-after":
            print("P| HDR %s=%s" % (h, v))
