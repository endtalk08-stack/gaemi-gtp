import json
d = json.load(open("/var/lib/gaemigtp-news/us-macro-news-state.json"))
print("KEYS", list(d.keys()))
items = d.get("items") or d.get("published") or []
print("COUNT", len(items))
for n in items:
    if n.get("category") == "지표":
        print("IND", n.get("published_at"), "|", n.get("source"), "|", (n.get("title_en") or "")[:140], "|", n.get("title"), "| issues", n.get("issues"), "| kw", n.get("keyword"), "| mk", n.get("markets"))
