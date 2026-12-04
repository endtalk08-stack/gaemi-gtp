import json
items = json.load(open("/var/lib/gaemigtp-news/us-macro-news-state.json")).get("items", [])
ind = [r for r in items if r.get("category") == "지표"]
for r in ind[:13]:
    print(json.dumps({k: (v[:120] if isinstance(v, str) else v) for k, v in r.items()}, ensure_ascii=False))
e = json.load(open("/var/lib/gaemigtp-news/us-econ-calendar-state.json"))
for r in (e.get("news") or [])[-8:]:
    print("OWN", json.dumps({k: (v[:100] if isinstance(v, str) else v) for k, v in r.items()}, ensure_ascii=False))
