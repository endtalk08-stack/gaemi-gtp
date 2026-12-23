"""Offline production regression; no AI/API calls, only mock articles and clock."""
import datetime as dt
import sys
from unittest.mock import patch
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend import us_popular_close as us

assert all(kr.feature_move(x) for x in (-30,-10,10,30))
assert not any(kr.feature_move(x) for x in (-9.99,0,9.99,None,True,float("nan")))
assert kr.INTRADAY_SLOTS == {11,13,19}
assert kr.AFTER_HOURS_RANK_KEY.endswith("kr-after-hours.json")
now=dt.datetime(2026,12,24,19,0,tzinfo=kr.KST)
changes=[10,-10,9.99,-9.99,15,-15,20]+[0]*13
board={"ok":True,"market":"kr","rank_as_of":now.isoformat(),"items":[{"rank":i+1,"name":"테스트"+str(i+1),"change_pct":c} for i,c in enumerate(changes)]}
earlier={"rows":[{"name":"테스트5","called_at":"2026-12-24T11:01:00+09:00","status":"model_skip"},{"name":"테스트6","called_at":"2026-12-23T11:01:00+09:00","status":"raw_response"}]}
clock=[0.0]; calls=[]; collects=[]; publications=[]; memory={}
real_dt=dt.datetime
class Clock(real_dt):
    @classmethod
    def now(cls,tz=None):return now+dt.timedelta(seconds=clock[0])
def collect(row,mark):
    collects.append(row["rank"])
    if row["rank"]==7:return []
    return [{"title":"테스트","description":"테스트","url":"https://example.test/"+str(row["rank"]),"published_at":mark.isoformat()}]
def call(row,papers):
    calls.append((row["rank"],clock[0]))
    clock[0]+=2
    if row["rank"]==2:return {"kind":"skip"}, {"tokens":0}
    return {"kind":"news","headline_keyword":"계약 체결로 상승","lines":["첫 문장.","둘째 문장."],"source_ids":[1]}, {"tokens":0}
def save(value,key):memory[key]=value
def publish(report,rank):
    assert kr.publish_intraday(report,lambda key:memory.get(key),save,only_rank=rank)==1
    publications.append(rank)
with patch.object(kr.dt,"datetime",Clock),patch.object(kr.time,"monotonic",lambda:clock[0]),patch.object(kr.time,"sleep",lambda s:clock.__setitem__(0,clock[0]+s)):
    report=kr.run(board,now,collect,groq=call,feature_only=True,summary_slot="19",earlier=earlier,publish_row=publish)
assert report["feature_only"] and report["completed"] and report["calls"]==3
assert collects==[1,2,6,7] and [x[0] for x in calls]==[1,2,6]
assert publications==[1,6]
assert all(b[1]-a[1]>=302 for a,b in zip(calls,calls[1:]))
assert report["rows"][4]["status"]=="already_analyzed_today"
assert report["rows"][2]["status"]=="below_feature_threshold"
assert report["rows"][6]["status"]=="no_collected_news"
assert all(x["feature_only"] and abs(x["change_pct"])>=10 for x in memory[kr.PUBLIC_SUMMARY_KEY]["items"])
# Closing windows and the actual NYSE Christmas Eve early close.
assert us.analysis_slot(dt.datetime(2026,12,24,1,0,tzinfo=kr.KST))=="mid"
assert us.analysis_slot(dt.datetime(2026,12,24,6,2,tzinfo=kr.KST))=="close"
assert us.analysis_slot(dt.datetime(2026,12,25,3,2,tzinfo=kr.KST))=="close"
assert us.analysis_slot(dt.datetime(2026,12,25,6,2,tzinfo=kr.KST)) is None
assert us.analysis_slot(dt.datetime(2026,12,26,1,0,tzinfo=kr.KST)) is None
print("FEATURE_MOVE_TEST_PASS calls=3 published=2 threshold=10 dedupe=on spacing=300; US mid/close windows PASS")
