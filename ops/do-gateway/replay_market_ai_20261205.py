#!/usr/bin/env python3
"""Read-only replay: run the market AI once for usdkrw and us10y WITHOUT publishing; print the exact
message the AI gets and the exact answer. Nothing is written to R2."""
import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
now = dt.datetime.now(dt.timezone.utc)
ids = ["usdkrw", "us10y"]
quotes = m.fetch_quotes(ids)
print("MODEL=" + m.MODEL)
for a in ids:
    captured = {}
    def groq(message, _c=captured):
        result, tokens = m.call_groq(message)
        _c["answer"] = result
        return result, tokens
    out = m.analyze(a, now=now, quotes=quotes, groq=groq)
    print("######## %s status=%s" % (a, out.get("status")))
    print("---- MESSAGE GIVEN TO THE AI ----")
    print(out.get("user_message"))
    print("---- AI ANSWER ----")
    print(json.dumps(captured.get("answer"), ensure_ascii=False, indent=1))
