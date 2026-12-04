import json
d = json.load(open("/var/lib/gaemigtp-news/us-stock-logos.json"))["items"]
print("COUNT", len(d))
print("NONE", [k for k, v in d.items() if not v])
for s in ("PLTR", "ORCL", "AVGO", "TSM", "SKHY", "ANT", "MSFT", "NVDA", "CRM", "AMD", "MU"):
    print(s, repr(d.get(s, "<not asked>")))
