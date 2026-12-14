"""Read-only check after PR #751: deployed Reuters collector keeps only US news. No collection, AI or writes."""
import json,pathlib,subprocess,sys
APP="/opt/gaemigtp-news/app"
src=pathlib.Path(APP+"/backend/us_reuters_own_news.py").read_text()
print("DEPLOYED_US_FILTER="+str("def us_related" in src),flush=True)
for name in ("gaemigtp-us-reuters-own-news.timer","gaemigtp-us-reuters-own-news.service"):
    r=subprocess.run(["systemctl","show",name,"--property=ActiveState,UnitFileState,Result,LastTriggerUSec,ExecMainStatus"],capture_output=True,text=True)
    print("UNIT="+json.dumps({"name":name,**dict(l.split("=",1) for l in r.stdout.splitlines() if "=" in l)}),flush=True)
r=subprocess.run(["journalctl","-u","gaemigtp-us-reuters-own-news.service","--since","-20min","--no-pager","-o","cat"],capture_output=True,text=True)
for line in r.stdout.splitlines()[-6:]:print("LOG="+line[:400],flush=True)
sys.path.insert(0,APP)
from backend.us_reuters_own_news import category
for t in ["India's Nifty falls as oil prices rise","Japan's core CPI rises","Oil prices rise on supply fears","Gold falls as Fed rate hike bets rise","US jobless claims fall"]:
    print("SAMPLE="+json.dumps([t,category(t)],ensure_ascii=False),flush=True)
p=pathlib.Path("/var/lib/gaemigtp-news/us-reuters-own-news-state.json")
if p.exists():
    d=json.loads(p.read_text());print("STATE="+json.dumps({"last_checked":d.get("last_checked"),"items":len(d.get("items",[])),"article_calls":d.get("article_calls"),"backoff_until":d.get("backoff_until")}),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
