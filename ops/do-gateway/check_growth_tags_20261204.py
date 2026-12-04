import json, re
p = "/var/lib/gaemigtp-news/us-macro-news-state.json"
items = json.load(open(p)).get("items", [])
rx = re.compile(r"GDP|성장|growth|경기|PMI|ISM|침체|recession", re.I)
ind = [r for r in items if r.get("category") == "지표"]
print("TOTAL", len(items), "INDICATOR", len(ind))
for r in ind:
    t = (r.get("title") or "") + " " + (r.get("title_ko") or r.get("ko") or "")
    if rx.search(t) or any(rx.search(x) for x in r.get("issues", [])):
        print(r.get("published") or r.get("time"), "|", r.get("issues"), "|", (r.get("title") or "")[:110], "|", (r.get("title_ko") or r.get("ko") or "")[:60])
from collections import Counter
c = Counter(x for r in ind for x in r.get("issues", [])[:1])
print("FIRST_TAGS", c.most_common(30))
