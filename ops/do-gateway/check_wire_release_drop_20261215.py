"""Read-only after PR #762 deploy: count FinancialJuice rows in R2 MACROFEED.json that still have the
"Actual ... (Forecast|Previous" release format, and confirm the deployed collector has the rule. No writes."""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job
print("DEPLOYED_RULE=" + str(hasattr(job, "WIRE_RELEASE_FORMAT")), flush=True)
with job.retention_request("GET", "news/stocks/us/MACROFEED.json") as r:
    d = json.loads(r.read())
wire = [i for i in d.get("items") or [] if i.get("source") == "FinancialJuice"]
left = [i for i in wire if job.WIRE_RELEASE_FORMAT.search(str(i.get("title_en") or ""))]
print("R2_GENERATED=" + str(d.get("generated_at")), flush=True)
print("WIRE_ROWS=" + str(len(wire)), flush=True)
print("RELEASE_FORMAT_LEFT=" + str(len(left)), flush=True)
for i in left:
    print("LEFT=" + json.dumps({k: i.get(k) for k in ("title_en", "published_at")}, ensure_ascii=False), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
