"""Read-only: read the published R2 REUTERSOWN.json after removing 5 foreign items. No writes."""
import json,os,sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line=line.strip()
    if line and not line.startswith("#") and "=" in line:
        k,v=line.split("=",1);os.environ.setdefault(k.strip().removeprefix("export ").strip(),v.strip().strip("'\""))
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_macro_news as job
with job.retention_request("GET","news/stocks/us/REUTERSOWN.json") as r:d=json.loads(r.read())
items=d.get("items") or []
print("R2_GENERATED="+str(d.get("generated_at"))+" R2_ITEMS="+json.dumps([[i.get("id"),i.get("keyword")] for i in items],ensure_ascii=False),flush=True)
REMOVE={"17c23bc90491548a","3479aa5551e71a19","3bc6c716c43b1cce","56ac3d3e34e883cb","98dbe61042491812"}
print("R2_FOREIGN_LEFT="+json.dumps([i.get("id") for i in items if i.get("id") in REMOVE]),flush=True)
s=json.loads(Path("/var/lib/gaemigtp-news/us-reuters-own-news-state.json").read_text())
print("STATE_ITEMS="+json.dumps([i.get("id") for i in s.get("items",[])])+" DIRTY="+str(s.get("dirty")),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
