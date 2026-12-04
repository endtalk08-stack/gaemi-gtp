"""Read-only test: 뉴욕증시 마감 AI (no save). Runs the app code with the news-worker env."""
import os, subprocess
env = dict(os.environ)
for path in ("/etc/gaemigtp/news-worker.env",):
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
CODE = r'''
import datetime as dt, json, re
from backend import us_market_ai as m
now = dt.datetime.now(dt.timezone.utc)
m.ASSETS["close"] = {"naver_queries": ["뉴욕증시 마감", "뉴욕증시", "미국 증시 마감"],
    "naver_words": re.compile(r"뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수|나스닥|다우|S&P", re.I),
    "name": "뉴욕증시"}
quotes = m.fetch_quotes(["nasdaq", "sp500", "dow"])
rows, stats = m.collect_naver("close", now)
print("STATS", stats)
for i, r in enumerate(rows, 1):
    print("  [%d]" % i, r["_published"].astimezone(m.KST).strftime("%m-%d %H:%M"), bool(r.get("body")), r["title"])
SYSTEM = """너는 미국 증시 마감 뉴스를 한국 개인투자자에게 쉽게 설명하는 분석가야.
주어진 기사와 지수 등락만 근거로 오늘 뉴욕증시가 왜 이렇게 마감했는지 정리해.
1. 지정된 JSON으로만 답해.
2. lines는 2~3문장, 해요체. 첫 문장에 가장 직접적인 이유를 써. 기사에 없는 이유는 지어내지 마.
3. 지수 등락 수치는 기사 말고 위에 준 수치를 써.
4. hashtags는 개수 제한 없이 기사에 나온 핵심 재료를 짧은 명사구로 (# 없이)."""
SCHEMA = {"name": "index_close", "strict": True, "schema": {"type": "object", "additionalProperties": False,
    "required": ["lines", "hashtags"], "properties": {"lines": {"type": "array", "items": {"type": "string"}},
    "hashtags": {"type": "array", "items": {"type": "string"}}}}}
m.SYSTEM_PROMPT, m.RESPONSE_SCHEMA = SYSTEM, SCHEMA
msg = ["지수 마감:"] + ["- %s: %s" % (m.ASSETS[a]["name"], m.describe(a, quotes[a])) for a in ("nasdaq", "sp500", "dow") if a in quotes]
msg.append("\n기사:")
for i, r in enumerate(rows, 1):
    msg.append("[%d] (%s KST) %s / %s" % (i, r["_published"].astimezone(m.KST).strftime("%m-%d %H:%M"), r["title"], (r.get("body") or r.get("description") or "")[:m.BODY_CHARS]))
msg = "\n".join(msg)
print("QUOTES", "\n".join(msg.split("\n기사:")[0].splitlines()))
result, tokens = m.call_groq(msg)
print("TOKENS", tokens)
print(json.dumps(result, ensure_ascii=False, indent=1))
'''
out = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app",
                     env=env, capture_output=True, text=True, timeout=240)
print(out.stdout[-6000:]); print(out.stderr[-2000:])
