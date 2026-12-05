"""Diagnose the NVDA Groq failure: same request shape, print the HTTP error body (1 call)."""
import json, os, sys, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
from backend.services.news_feed import fetch_stock_news
stock = job.read_top20()[0]
raw = fetch_stock_news(stock["name"], market="미국", limit=50, raise_on_error=True)
arts = job.attach_bodies(job.select_articles(stock, raw))
msg = job.build_user_message(stock, arts)
print("symbol", stock["symbol"], "articles", len(arts), "chars", len(msg))
payload = {"model": job.MODEL, "temperature": 0.2, "max_completion_tokens": 1000, "reasoning_effort": "low",
           "response_format": {"type": "json_schema", "json_schema": job.RESPONSE_SCHEMA},
           "messages": [{"role": "system", "content": job.SYSTEM_PROMPT}, {"role": "user", "content": msg}]}
req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",
    data=json.dumps(payload, ensure_ascii=False).encode(), method="POST",
    headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"].strip(), "Content-Type": "application/json",
             "User-Agent": "gaemiGTP-us-news-ai/1.0"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        b = json.load(r)
    print("OK finish", b["choices"][0].get("finish_reason"), "usage", b.get("usage", {}).get("total_tokens"))
    print(b["choices"][0]["message"]["content"][:600])
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read()[:600].decode("utf-8", "replace"))
