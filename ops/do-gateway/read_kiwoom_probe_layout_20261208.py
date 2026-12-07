"""Inspect existing read-only Kiwoom diagnostics, without accessing credentials."""
import ast, json
from pathlib import Path
base=Path("/opt/gaemigtp-news/app/backend")
for name in ("kiwoom_probe.py","kiwoom_fe_realtime_probe.py"):
    p=base/name
    if not p.is_file() or p.is_symlink():
        print("PROBE_MISSING="+name,flush=True);continue
    src=p.read_text(encoding="utf-8")
    tree=ast.parse(src)
    print("PROBE_LAYOUT="+json.dumps({"file":name,"functions":[{"name":n.name,"line":n.lineno,"end":n.end_lineno} for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]}),flush=True)
    # Only inspect executable code structure; redact any line with potential embedded secret.
    for i,line in enumerate(src.splitlines(),1):
        lower=line.lower()
        if any(x in lower for x in ("password","secret","appkey","app_key","api_key","authorization","bearer","token","credential")):
            if not any(x in line for x in ("def ","import ","fetch_us_quote(","_register_fe(","issue_access_token(")):
                continue
        if any(x in lower for x in ("websocket","register","reg","jmcode","stex_tp","stk_cd","symbol","ticker","probe","quote","return_code","return_msg","fe_","async ","await ","timeout","print(","if __name__","def main","argv")):
            print(f"CODE {name}:{i}: {line[:240]}",flush=True)
