#!/usr/bin/env python3
"""Read-only (owner 2026-12-08): which AI model do the market and the stock analysis really use on the server?"""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as market
from backend import us_news_ai_daily as stock
print("M| market code MODEL=%s" % market.MODEL)
print("M| stock code MODEL=%s" % stock.MODEL)
try:
    dry = json.loads(Path("/var/lib/gaemigtp-news/us-market-ai-dry.json").read_text(encoding="utf-8"))
    print("M| last market dry file model=%s generated_at=%s" % (dry.get("model"), dry.get("generated_at")))
except Exception as exc:
    print("M| market dry file: %s" % type(exc).__name__)
data = stock.read_r2_json("news/ai/us/TOP20.json") or {}
models = {}
for item in data.get("items") or []:
    models[item.get("model")] = models.get(item.get("model"), 0) + 1
print("M| stock list items by model=%s" % json.dumps(models, ensure_ascii=False))
