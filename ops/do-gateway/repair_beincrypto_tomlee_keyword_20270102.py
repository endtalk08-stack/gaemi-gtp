"""Correct exactly the verified false keyword, preserving title, body, source, dates and other articles."""
import sys,json,fcntl,datetime as dt
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_beincrypto_ko as m
ident="a93e709d14dbbd27";old="연준 AI 금리 인상";new="톰 리, 연준 완화·AI 랠리 전망"
with open(str(m.STATE_PATH)+".lock","a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    state=m.read_state(m.STATE_PATH)
    matched=[r for r in state["items"] if r.get("id")==ident and "톰 리" in r.get("title","")]
    if len(matched)!=1:raise SystemExit("source_identity_not_found")
    row=matched[0]
    if row.get("keyword") not in (old,new):raise SystemExit("keyword_different")
    row["keyword"]=new;row["issues"]=[new]
    state["dirty"]=True;m.write_state(state,m.STATE_PATH)
    m.upload({"ok":True,"provider":m.PROVIDER,"publication_enabled":True,"generated_at":dt.datetime.now(dt.timezone.utc).isoformat(),"items":state["items"]})
    state["dirty"]=False;m.write_state(state,m.STATE_PATH)
    print("BEIN_KEYWORD_FIXED="+json.dumps({"id":ident,"keyword":row["keyword"],"items":len(state["items"])},ensure_ascii=False),flush=True)
