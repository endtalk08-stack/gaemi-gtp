import json, glob, os
p = "/var/lib/gaemigtp-news/us-news-ai-state.json"
try:
    d = json.load(open(p)); print("STATE_KEYS", list(d.keys())[:20])
except Exception as e:
    print("STATE_ERR", e)
for f in sorted(glob.glob("/var/lib/gaemigtp-news/*news-ai*"))[:10]:
    print("FILE", f, os.path.getsize(f))
def walk(o):
    if isinstance(o, dict):
        if o.get("status") == "ok" and o.get("symbol"):
            yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
seen = set()
for it in walk(d if 'd' in dir() else {}):
    k = (it.get("symbol"), it.get("headline_keyword") or it.get("keyword"))
    if k in seen: continue
    seen.add(k)
    print(it.get("symbol"), it.get("change_pct"), "|", it.get("headline_keyword") or it.get("keyword"), "|", (it.get("lines") or [""])[0][:90], "|", it.get("analyzed_at") or it.get("generated_at"))
