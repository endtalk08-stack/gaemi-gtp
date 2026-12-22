"""Offline regression: 20 closing ranks, five minutes between calls, same public feed."""
import datetime as dt
from unittest.mock import patch
import sys
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m

now=dt.datetime(2026,12,23,15,30,tzinfo=m.KST)
board={"ok":True,"market":"kr","rank_as_of":now.isoformat(),"items":[{"rank":i,"name":"테스트"+str(i),"change_pct":1.5} for i in range(1,21)]}
pinned=m.rank10(board,now,limit=m.CLOSE_RANK_LIMIT)
assert [r["rank"] for r in pinned[1]]==list(range(1,21))
assert len(m.rank10(board,now)[1])==10
try:
    m.rank10({**board,"items":board["items"][:-1]},now,limit=20)
except ValueError as exc:
    assert str(exc)=="incomplete_top20"
else:
    raise AssertionError("accepted incomplete rank20")
clock=[0.0]; calls=[]; publications=[]; memory={}
real_datetime=dt.datetime
class Clock(real_datetime):
    @classmethod
    def now(cls,tz=None):return now+dt.timedelta(seconds=clock[0])
def call(row,papers):
    calls.append((row["rank"],clock[0]));clock[0]+=2
    return {"headline_keyword":"계약 체결로 상승","lines":["첫 문장.","둘째 문장."],"source_ids":[1]}, {"tokens":0}
def save(value,key): memory[key]=value
def publish(report,rank):
    assert m.publish_intraday(report,lambda key:memory.get(key),save,only_rank=rank)==1
    publications.append((rank,clock[0]))
with patch.object(m.dt,"datetime",Clock),patch.object(m.time,"monotonic",lambda:clock[0]),patch.object(m.time,"sleep",lambda s:clock.__setitem__(0,clock[0]+s)):
    report=m.run(board,now,lambda row,mark:[{"title":"테스트","description":"테스트","url":"https://example.test/"+str(row["rank"]),"published_at":mark.isoformat()}],groq=call,pinned=pinned,publish_row=publish)
assert report["completed"] and report["calls"]==20
assert [i for i,t in calls]==list(range(1,21))
assert all(calls[i+1][1]-publications[i][1]>=300 for i in range(19))
assert [i for i,t in publications]==list(range(1,21))
assert len(memory[m.PUBLIC_SUMMARY_KEY]["items"])==20
assert any(x["id"].endswith("-close-20") for x in memory[m.PUBLIC_SUMMARY_KEY]["items"])
assert clock[0]<9000
print("CLOSE_TOP20_PASS ranks=20 calls=20 published=20 elapsed="+str(clock[0])+" gap=300")
