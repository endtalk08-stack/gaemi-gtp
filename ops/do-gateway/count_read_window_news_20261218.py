"""Read-only: count the public news rows the 모아 읽기 list reads (R2 objects), by age, and list rows whose
wording names a time (오늘/내일/예정 ...). No writes."""
import collections
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

now = dt.datetime.now(dt.timezone.utc)
KST = dt.timezone(dt.timedelta(hours=9))
print("NOW_KST=" + now.astimezone(KST).isoformat(), flush=True)


def get(key):
    try:
        with job.retention_request("GET", key) as r:
            return json.loads(r.read())
    except Exception as exc:
        print("GET_ERROR %s %s" % (key, type(exc).__name__), flush=True)
        return {}


def stamp(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


rows = []
for key in ("news/stocks/us/MACROFEED.json", "news/stocks/us/OWNNEWS.json", "news/stocks/us/BITCOINOWN.json"):
    for r in get(key).get("items") or []:
        rows.append((key.split("/")[-1], r, r.get("published_at")))
alp = get("news/stocks/us/ALPACAOWN.json")
print("ALPACA_PUBLICATION_ENABLED=%s" % alp.get("publication_enabled"), flush=True)
for r in (alp.get("items") or [])[:200]:
    rows.append(("ALPACAOWN.json", r, r.get("published_at")))
for r in get("news/ai/us/MARKET.json").get("items") or []:
    if r.get("status") == "ok":
        rows.append(("MARKET.json", {"source": "개미지티피", "category": "시장AI:" + str(r.get("asset")),
                                     "title": " ".join(r.get("lines") or [])}, r.get("generated_at")))

TIME_WORDS = re.compile(r"오늘|내일|어제|금일|익일|이번 주|다음 주|오전|오후|새벽|오늘 밤|예정|앞두고|발표된다|할 것으로|지금|현재|방금")
buckets = [(0, 3), (3, 6), (6, 12), (12, 24)]
count = collections.Counter()
chars = collections.Counter()
by_kind = collections.defaultdict(collections.Counter)
samples = collections.defaultdict(list)
for obj, r, published in rows:
    when = stamp(published)
    if not when:
        continue
    age = (now - when).total_seconds() / 3600
    if age < -0.1 or age >= 24:
        continue
    text = " ".join(str(r.get(k) or "") for k in ("title", "summary", "body"))
    text = re.sub(r"\s+", " ", text).strip()
    title = re.sub(r"\s+", " ", str(r.get("title") or "")).strip()
    speak = (r.get("body") or r.get("summary") or title) if r.get("body_only") or obj in ("ALPACAOWN.json",) else (
        title + (". " + str(r.get("summary")) if r.get("summary") and r.get("summary") != title else ""))
    speak = re.sub(r"\s+", " ", str(speak))[:1200]
    kind = "%s|%s|%s" % (obj, r.get("source"), r.get("category"))
    for lo, hi in buckets:
        if lo <= age < hi:
            count[(lo, hi)] += 1
            chars[(lo, hi)] += len(speak)
            by_kind[kind][(lo, hi)] += 1
    m = TIME_WORDS.findall(text)
    if m and len(samples[kind]) < 4:
        samples[kind].append({"age_h": round(age, 1), "words": sorted(set(m)), "text": text[:160]})
    if m:
        by_kind[kind]["timeword"] += 1
for lo, hi in buckets:
    print("BUCKET %02d-%02dh rows=%d chars=%d" % (lo, hi, count[(lo, hi)], chars[(lo, hi)]), flush=True)
for kind, c in sorted(by_kind.items(), key=lambda kv: -sum(v for k, v in kv[1].items() if k != "timeword")):
    print("KIND %s 0-3=%d 3-6=%d 6-12=%d 12-24=%d timeword=%d" % (
        kind, c[(0, 3)], c[(3, 6)], c[(6, 12)], c[(12, 24)], c["timeword"]), flush=True)
for kind, s in samples.items():
    for x in s:
        print("TIMEWORD " + kind + " " + json.dumps(x, ensure_ascii=False), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
