"""User-authorized removal of newly connected BeInCrypto only, no other data or service changes."""
import sys,json,datetime as dt,fcntl
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_beincrypto_ko as m
from backend import kr_popular_full10_test as kr
kr.storage_environment()
now=dt.datetime.now(dt.timezone.utc)
with open(str(m.STATE_PATH)+".lock","a") as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 state=m.read_state(m.STATE_PATH)
 published=len(state.get("items",[]));pending=len(state.get("source_pending",{}))
 if any(x.get("provider")!=m.PROVIDER for x in state.get("items",[])):raise SystemExit("unexpected_provider")
 state.clear()
 state.update(items=[],attempts={},source_pending={},dirty=True,last_checked=now.isoformat(),backoff_until=(now+dt.timedelta(days=365)).isoformat(),review_reason="user_removed_beincrypto")
 m.write_state(state,m.STATE_PATH)
 m.upload({"ok":True,"provider":m.PROVIDER,"publication_enabled":False,"generated_at":now.isoformat(),"items":[]})
 state["dirty"]=False;m.write_state(state,m.STATE_PATH)
 print("BEIN_PURGED="+json.dumps({"published_removed":published,"pending_removed":pending,"remaining":len(state["items"]),"publication_enabled":False}),flush=True)
