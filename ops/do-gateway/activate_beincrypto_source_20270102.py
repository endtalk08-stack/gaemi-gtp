"""Run the approved independent BeInCrypto collector once, then report source and published counts."""
import sys,json,datetime as dt
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_beincrypto_ko as m
result=m.run()
state=m.read_state(m.STATE_PATH)
print("BEIN_ACTIVATION="+json.dumps({"result":result,"source_received":len(state.get("source_pending",{})),"published":[{"title":r.get("title"),"keyword":r.get("keyword"),"main_category":r.get("main_category"),"category":r.get("category"),"markets":r.get("markets")} for r in state["items"]],"pending_status":{k:v.get("status") for k,v in (state.get("source_pending") or {}).items()}},ensure_ascii=False),flush=True)
