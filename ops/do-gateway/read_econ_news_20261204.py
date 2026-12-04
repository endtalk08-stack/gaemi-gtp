import json
d = json.load(open("/var/lib/gaemigtp-news/us-econ-calendar-state.json"))
for n in d.get("news") or []:
    if n.get("category") in ("지표", "일정"):
        print("NEWS", n.get("published_at"), n.get("category"), "|", n.get("title"), "| kw", n.get("keyword"), "| issues", n.get("issues"), "| markets", n.get("markets"), "| sum", (n.get("summary") or "")[:200])
