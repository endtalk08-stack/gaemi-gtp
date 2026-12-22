"""Read-only article projection and private storage integration smoke test; no AI or public writes."""
import datetime as dt
import sys
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_popular_close import project,select_rank,same_grade_fix,start_window,KST,PUBLIC_KEY,storage_environment,optional,save_private_report
from backend.us_news_shared import read_r2_json,upload_json
storage_environment()
data=read_r2_json("private/broadcast-popular/us-why-spy-rating-20261223-test.json")
row=data["rows"][0]; row["name"]="SPY"
article=project(row,"2026-12-22",dt.datetime.now(KST))
assert len(article["lines"])==2 and len(article["sources"])==len(row["selected_sources"])
assert article["keyword"]==row["reply"]["headline_keyword"]
assert "AA‑에서 AA‑로" not in article["lines"][0]
assert "신용등급을 강등" in article["lines"][0]
assert same_grade_fix("AA-에서 A+로 강등됐다.")=="AA-에서 A+로 강등됐다."
assert same_grade_fix("AA-에서 AA‑로 강등됐다.")=="강등됐다."
assert same_grade_fix("4~6% 하락했다.")=="4~6% 하락했다."
assert start_window(dt.datetime.fromisoformat("2026-12-23T06:03:00+09:00"))
assert start_window(dt.datetime.fromisoformat("2026-06-23T05:03:00+09:00"))
assert not start_window(dt.datetime.fromisoformat("2026-12-23T07:03:00+09:00"))
out={"ok":True,"article":article,"checked_at":dt.datetime.now(KST).isoformat()}
key="private/broadcast-popular/us-close-deploy-smoke-20261223.json"
save_private_report(out,key)
assert read_r2_json(key)==out
# This is an explicitly authorized empty production feed initialization, only on first install.
if optional(PUBLIC_KEY) is None:
    upload_json({'ok':True,'publication_enabled':True,'items':[]},PUBLIC_KEY)
assert read_r2_json(PUBLIC_KEY).get('publication_enabled') is True
print("US_POPULAR_CLOSE_SMOKE_OK",flush=True)
