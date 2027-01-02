"""Temporarily pause only BeInCrypto editing/publication while keeping collected source records."""
import sys,json,datetime as dt,fcntl
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_beincrypto_ko as m
with open(str(m.STATE_PATH)+".lock","a") as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 state=m.read_state(m.STATE_PATH)
 state["backoff_until"]=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat()
 state["review_reason"]="operator_article_quality_review"
 m.write_state(state,m.STATE_PATH)
 print("BEIN_REVIEW="+json.dumps({"backoff_until":state["backoff_until"],"received":len(state.get("source_pending",{})),"published":[{"id":r["id"],"title":r.get("title"),"keyword":r.get("keyword"),"url":r.get("url"),"source_published_at":r.get("source_published_at")} for r in state["items"]],"prompt_keyword_only":"키워드는 기사의 핵심 사건을 3~6어절 내외의 자연스러운 한국어 문구 하나로 작성한다." in m.PROMPT},ensure_ascii=False),flush=True)
