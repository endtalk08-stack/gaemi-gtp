"""Read-only: today's industry picks file and the live heatmap stocks."""
import http.client, json, ssl, subprocess
from pathlib import Path
for u in ("gaemigtp-kiwoom-us-top20-https.service", "gaemigtp-kiwoom-us-top20-api.service"):
    print("UNIT", u, subprocess.run(["systemctl", "show", u, "-p", "ActiveState,ActiveEnterTimestamp"], capture_output=True, text=True).stdout.strip().replace("\n", " "))
c = http.client.HTTPSConnection("127.0.0.1", 443, context=ssl._create_unverified_context(), timeout=90)
c.request("GET", "/market/us-industries?include_stocks=1&view=heatmap", headers={"Host": "quotes.gaemigtp.com"})
r = c.getresponse(); d = json.load(r)
print("HTTP", r.status, "sort", d.get("sort"), "picked_day", d.get("picked_day"))
for it in d.get("items", []):
    print("SECTOR", it.get("key"), " ".join(f"{s.get('symbol')}:{round((s.get('trading_value') or 0)/1e6)}M" for s in it.get("stocks", [])))
p = Path("/var/lib/gaemigtp-news/us-industry-daily-picks.json")
if p.exists():
    f = json.loads(p.read_text()); print("FILE day", f.get("day"), "sectors", len(f.get("items", {})), "saved", f.get("saved_at"))
else:
    print("FILE missing")
