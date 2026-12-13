"""Read-only Reuters production verification. No collection or publication."""
import pathlib,subprocess,json,urllib.request,datetime
def unit(name):
    r=subprocess.run(["systemctl","show",name,"--property=LoadState,ActiveState,UnitFileState,Result,LastTriggerUSec,NextElapseUSecRealtime,ExecMainStatus"],capture_output=True,text=True)
    return dict(line.split("=",1) for line in r.stdout.splitlines() if "=" in line)
for name in ("gaemigtp-us-reuters-own-news.timer","gaemigtp-us-reuters-own-news.service","gaemigtp-us-econ-calendar.timer","gaemigtp-us-macro-news.timer"):
    print("UNIT="+json.dumps({"name":name,**unit(name)}),flush=True)
p=pathlib.Path("/var/lib/gaemigtp-news/us-reuters-own-news-state.json")
if p.exists():
    d=json.loads(p.read_text()); print("STATE="+json.dumps({"last_checked":d.get("last_checked"),"items":len(d.get("items",[])),"article_calls":d.get("article_calls"),"tokens":d.get("tokens"),"dirty":d.get("dirty"),"backoff_until":d.get("backoff_until"),"keywords":[r.get("keyword") for r in d.get("items",[])[:5]]},ensure_ascii=False),flush=True)
else:print("STATE=missing",flush=True)
try:
    req=urllib.request.Request("https://gaemigtp-main.pages.dev/news/macro/us",headers={"User-Agent":"gaemi-news-verification/1.0","Cache-Control":"no-cache"})
    with urllib.request.urlopen(req,timeout=15) as res:
        d=json.load(res);rows=d.get("items",[]);rr=[x for x in rows if x.get("provider")=="Reuters"]
        print("PUBLIC="+json.dumps({"http":res.status,"ok":d.get("ok"),"total":len(rows),"reuters":len(rr),"categories":list(set(r.get("category") for r in rr)),"rows":[{k:r.get(k) for k in ("category","keyword","body","body_only","published_at","ai_analyzed_at","issues","markets")} for r in rr[:3]],"bitcoin":sum(x.get("provider")=="The Block" for x in rows)},ensure_ascii=False),flush=True)
except Exception as e:print("PUBLIC_ERROR="+type(e).__name__+":"+str(e)[:150],flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
