"""Read already saved public-cap metadata. No new provider requests."""
import json,pathlib
p=pathlib.Path("/var/lib/gaemigtp-news/us-industry-featured-caps.json")
d=json.loads(p.read_text())
print("BITCOIN_EXISTING_CAPS="+json.dumps({"day":d.get("day"),"saved_at":d.get("saved_at"),"caps":{s:d.get("caps",{}).get(s) for s in ("MSTR","COIN","IREN")}},ensure_ascii=False),flush=True)
