import json
from pathlib import Path
p=Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
d=json.loads(p.read_text(encoding="utf-8"))
rows=[x for x in d.get("news",[]) if isinstance(x,dict) and x.get("category")=="투자의견" and "MU" in (x.get("tickers") or [])]
print("MICRON_ROWS="+json.dumps([{"id":x.get("id"),"title":x.get("title"),"issues":x.get("issues"),"data_source":x.get("data_source")} for x in rows],ensure_ascii=False),flush=True)
