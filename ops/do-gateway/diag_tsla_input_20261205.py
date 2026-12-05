"""Diagnose the TSLA analysis input: which 5 articles, body or not, the message, and one raw answer."""
import json, os, sys, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
from backend.services.news_feed import fetch_stock_news
stock = next(s for s in job.read_top20() if s["symbol"] == "TSLA")
raw = fetch_stock_news(stock["name"], market="미국", limit=50, raise_on_error=True)
print("name", stock["name"], "fetched", len(raw), "MAX_ARTICLES", job.MAX_ARTICLES)
arts = job.attach_bodies(job.select_articles(stock, raw))
for i, a in enumerate(arts, 1):
    print("ART", i, a["_published"].isoformat(), "|", a.get("source"), "|", a["title"][:90])
    print("   url", a["url"][:120])
    print("   desc_len", len(str(a.get("description") or "")), "body_len", len(a.get("body") or ""))
    print("   head", (a.get("body") or a.get("description") or "")[:160].replace("\n", " "))
msg = job.build_user_message(stock, arts)
print("MSG_CHARS", len(msg))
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
    print("RAW", b["choices"][0]["message"]["content"][:900])
except urllib.error.HTTPError as e:
    print("HTTP", e.code)
