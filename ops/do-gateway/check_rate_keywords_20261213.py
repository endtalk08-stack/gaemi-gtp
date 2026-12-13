"""Read-only keyword audit; no collection or AI calls."""
import json,pathlib,datetime
p=pathlib.Path("/var/lib/gaemigtp-news/us-reuters-own-news-state.json")
if p.exists():
    state=json.loads(p.read_text())
    rows=state.get("items",[])
    rate=[r for r in rows if r.get("category")=="금리"]
    print("RATE_AUDIT="+json.dumps({"all":len(rows),"rate_count":len(rate),"rates":[{k:r.get(k) for k in ("summary","keyword","issues","markets","ai_analyzed_at")} for r in rate],"other_examples":[{k:r.get(k) for k in ("category","keyword","issues","markets")} for r in rows if r.get("category")!="금리"][:3]},ensure_ascii=False),flush=True)
else:print("RATE_AUDIT=missing",flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
