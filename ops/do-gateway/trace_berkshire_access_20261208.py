"""Read-only inspection of existing authorized quote diagnostic and saved quote data."""
import json, os
from pathlib import Path
base=Path("/opt/gaemigtp-news/app/backend")
p=base/"kiwoom_probe.py"
print("EXISTING_PROBE="+json.dumps({"exists":p.is_file(),"symlink":p.is_symlink()},ensure_ascii=False),flush=True)
if p.is_file() and not p.is_symlink():
    import ast, hashlib
    raw=p.read_bytes()
    tree=ast.parse(raw)
    print("PROBE_METADATA="+json.dumps({"sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw),"functions":[n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))],"imports":[n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)]}),flush=True)
for path in (Path("/var/lib/gaemigtp-news/us-regular-last-verified.json"),Path("/var/lib/gaemigtp-news/us-industry-daily-picks.json")):
    try:
        data=json.loads(path.read_text())
        items=data.get("items",{})
        if isinstance(items,dict):
            matches=[{"key":k,"row":{f:v.get(f) for f in ("symbol","exchange","price","change_pct","received_at_ms","observed_at_ms","source","reference_close_date")}} for k,v in items.items() if isinstance(v,dict) and str(k).startswith("BRK")]
            print("SAVED="+json.dumps({"file":path.name,"day":data.get("day"),"rows":matches}),flush=True)
    except Exception as e: print("READ_ERROR="+type(e).__name__,flush=True)
