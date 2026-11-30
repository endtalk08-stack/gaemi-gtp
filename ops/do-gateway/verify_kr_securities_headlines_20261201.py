"""Read-only verification of deployed headline source and existing API data."""
import hashlib,json,subprocess,urllib.request,urllib.error,runpy
from pathlib import Path
def sha(raw): return hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()
source=Path("/opt/gaemigtp-news/app/backend/kr_headlines.py")
backup=Path("/var/lib/gaemigtp-news/.kr-headlines-predeploy-20261201/kr_headlines.py")
actual=sha(source.read_bytes()); old=sha(backup.read_bytes())
print("FILE_VERIFY="+json.dumps({"source":actual,"source_matches":actual=="94903f823278943ac646acf9f202e98da8e66f97","backup_preserved":old=="feb4e0f6eea11595489a5945887f9167b9076b50"}),flush=True)
assert actual=="94903f823278943ac646acf9f202e98da8e66f97"
assert old=="feb4e0f6eea11595489a5945887f9167b9076b50"
for unit in ("gaemigtp-kr-headlines.timer","gaemigtp-kr-headlines.service"):
    r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,Result,LastTriggerUSec,NextElapseUSecMonotonic,ExecMainStartTimestamp"],capture_output=True,text=True,timeout=10)
    print("UNIT="+json.dumps({"unit":unit,"state":r.stdout.splitlines()}),flush=True)
ns=runpy.run_path(str(source),run_name="headline_verify_only")
classify=ns["classify_title"]
# The Pages preview uses the same existing R2 binding and unchanged API as production.
for host in ("https://gaemigtp-main.pages.dev","https://76c71e4b.gaemigtp-main.pages.dev"):
    try:
        req=urllib.request.Request(host+"/news/headlines",headers={"User-Agent":"gaemiGTP-verification/1.0"})
        with urllib.request.urlopen(req,timeout=15) as response:
            payload=json.load(response)
        items=payload.get("items",[])
        kinds=[classify(item.get("title","")) for item in items]
        print("API_RESULT="+json.dumps({"host":host,"ok":payload.get("ok"),"generated_at":payload.get("generated_at"),"count":len(items),"stock":kinds.count("stock"),"macro":kinds.count("macro"),"unrelated":kinds.count(None),"sample":[{"title":x.get("title"),"source":x.get("source")} for x in items[:6]]},ensure_ascii=False),flush=True)
    except Exception as e:
        print("API_UNVERIFIED="+json.dumps({"host":host,"error":type(e).__name__,"detail":str(e)[:120]}),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
