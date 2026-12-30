"""Correct only the verified first FOMC minutes article in both calendar state and public feed."""
import copy, datetime as dt, json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_econ_calendar as cal, us_macro_news as macro
from backend.kr_popular_full10_test import storage_environment
from backend.us_news_shared import read_r2_json

IDENT = "2cc2fb4b219eb4ee"
URL = "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm"
KEYWORD = "연준 의사록 추가 금리 인상 가능성"
SUMMARY = ("연준이 공개한 12월 8~9일 FOMC 의사록에 따르면, 위원들은 당시 물가 상승률이 2% 목표를 웃도는 가운데 기준금리를 0.25%포인트 인상해 연 4.00~4.25% 범위로 결정했다.\n\n"
           "거의 모든 참석자는 추가 금리 인상이 필요할 가능성이 높다고 판단했으며, 관세와 에너지 가격, 데이터센터 투자에 따른 물가 압력을 우려하면서 향후 정책 결정은 경제지표와 전망, 위험 요인에 따라 이뤄질 것이라고 밝혔다.")
storage_environment()
def idle():
    p = subprocess.run(["systemctl","show","gaemigtp-us-econ-calendar.service","-p","ActiveState","--value"],capture_output=True,text=True,check=True)
    return p.stdout.strip() == "inactive"
def checked(items):
    rows=[r for r in items if r.get("id")==IDENT]
    assert len(rows)==1 and rows[0]["source_url"]==URL and rows[0]["article_format"]=="fed_two_sentence_summary"
    assert rows[0]["published_at"]=="2026-12-30T19:00:00+00:00"
    assert rows[0]["keyword"] in ("연준 금리 인상 2026",KEYWORD)
    return rows[0]
def corrected(row, now):
    return {**row,"summary":SUMMARY,"keyword":KEYWORD,"issues":[KEYWORD],"updated_at":now.isoformat()}
for _ in range(15):
    if idle():
        break
    time.sleep(2)
else:
    raise RuntimeError("calendar_busy_no_changes")
before=cal.STATE_PATH.read_bytes()
state=json.loads(before)
pub=read_r2_json(cal.NEWS_KEY)
assert isinstance(pub,dict) and pub.get("ok") is True
srow=checked(state["news"])
prow=checked(pub["items"])
assert srow==prow, "state_public_article_mismatch"
now=dt.datetime.now(dt.timezone.utc)
replacement=corrected(srow,now)
if srow["summary"]==SUMMARY and srow["keyword"]==KEYWORD:
    print("FOMC_MINUTES_ALREADY_CORRECTED")
    sys.exit(0)
next_state=copy.deepcopy(state)
next_state["news"]=[replacement if r.get("id")==IDENT else r for r in state["news"]]
next_pub={**pub,"generated_at":now.isoformat(),"items":[replacement if r.get("id")==IDENT else r for r in pub["items"]]}
assert read_r2_json(cal.NEWS_KEY)==pub and cal.STATE_PATH.read_bytes()==before and idle(), "concurrent_change_no_write"
cal.write_state(next_state)
try:
    macro.upload_json(next_pub,cal.NEWS_KEY)
except Exception:
    if cal.read_state()==next_state and idle():
        cal.write_state(state)
    raise
after=read_r2_json(cal.NEWS_KEY)
assert after==next_pub
assert checked(cal.read_state()["news"])==replacement
assert [r for r in after["items"] if r.get("id")!=IDENT]==[r for r in pub["items"] if r.get("id")!=IDENT]
print("FOMC_MINUTES_CORRECTED="+json.dumps({"id":IDENT,"keyword":KEYWORD,"other_rows_preserved":len(pub["items"])-1},ensure_ascii=False))
