"""Read-only after PR #761 deploy: print fresh FinancialJuice rows from R2 MACROFEED.json so the
deployed /news/headlines logic can be replayed (site is behind Cloudflare Access). No writes."""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job
with job.retention_request("GET", "news/stocks/us/MACROFEED.json") as r:
    d = json.loads(r.read())
cut = datetime.now(timezone.utc) - timedelta(hours=26)
keys = ("source", "category", "rule_category", "title", "title_en", "headline_keyword",
        "headline_keyword_includes_subject", "wire_subject", "url", "published_at", "translated_at")
rows = []
for i in d.get("items") or []:
    if i.get("source") != "FinancialJuice":
        continue
    try:
        at = datetime.fromisoformat(str(i.get("published_at")).replace("Z", "+00:00"))
    except ValueError:
        continue
    if at >= cut:
        rows.append({k: i.get(k) for k in keys if k in i})
print("R2_GENERATED=" + str(d.get("generated_at")), flush=True)
print("WIRE_ROWS_26H=" + str(len(rows)), flush=True)
for row in rows:
    print("ROW=" + json.dumps(row, ensure_ascii=False), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
