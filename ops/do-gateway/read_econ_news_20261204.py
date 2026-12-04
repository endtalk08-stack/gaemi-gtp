import json, datetime as dt
p = "/var/lib/gaemigtp-news/us-econ-calendar-state.json"
d = json.load(open(p))
print("KEYS", list(d.keys()))
now = dt.datetime.now(dt.timezone.utc)
for it in d.get("items") or []:
    if it.get("kind") or not it.get("actual"):
        continue
    t = dt.datetime.fromisoformat(str(it.get("time")).replace("Z", "+00:00"))
    if now - t <= dt.timedelta(days=4):
        r = it.get("raw") or {}
        print("ECON", it.get("time"), "|", it.get("title"), "|", it.get("en"), "| a", it.get("actual"), "f", it.get("forecast"), "p", it.get("previous"), "| imp", it.get("importance") or r.get("importance"))
for k, v in d.items():
    if k != "items" and isinstance(v, (list, dict)):
        s = json.dumps(v, ensure_ascii=False)
        print("STATE", k, s[:1500])
