import copy
import datetime as dt
import unittest
import urllib.error
from unittest.mock import patch
from backend import us_sector_why_up as m

NOW=dt.datetime(2026,12,30,10,1,tzinfo=m._NY)
def snapshot(now=NOW, rates=(3,1,-.1),mode="live"):
    day=now.astimezone(m._NY).date().isoformat()
    rows=[]
    for i,((code,name),rate) in enumerate(zip([(r["code"],r["name"]) for r in m.unified.load_registry()["markets"]["us"]],[*rates,-3,-2,-1])):
        rows.append({"code":code,"name":name,"rank":[1,2,3,36,35,34][i],"change_pct":rate,"stocks":[]})
    return {"ok":True,"market":"us","source":m.unified.SOURCE,"mode":mode,"session_date":day,"stale":False,
            "members_partial":True,"sector_count":36,"valid_count":36,"member_selection":m.unified.MEMBER_SELECTION,"valid_until_ms":int((now+dt.timedelta(hours=2)).timestamp()*1000),"as_of":now.isoformat(),"fetched_at":now.isoformat(),"items":rows[:3],"weak_items":rows[3:]}

def papers(sector, event="a"):
    return [{"id":i,"title":"미국 "+sector["name"]+" 업종 "+("하락" if m.down(sector) else "상승")+" 원인","body":"미국 "+sector["name"]+" 업종이 "+("수요 둔화 소식에 하락했다." if m.down(sector) else "공급 확대 소식에 상승했다."),
            "url":f"https://{host}.example/{event}","at":NOW.isoformat()} for i,host in ((1,"first"),(2,"second"))]
def answer(sector,keyword="공급계약 확대 기대에 상승"):
    if m.down(sector):return {"kind":"news","title":sector["name"]+" 업종 수요 둔화에 약세","headline_keyword":"수요 전망 둔화로 하락","lines":["수요 둔화가 업종에 반영됐다."],"source_ids":[1,2]}
    return {"kind":"news","title":sector["name"]+" 업종 공급 확대에 강세","headline_keyword":keyword,
            "lines":["공급계약 확대 기대가 업종에 반영됐다.","관련 기업의 수요 개선 기대가 확산됐다.","신규 주문 사실이 확인됐다."],"source_ids":[1,2]}

class USSector(unittest.TestCase):
    def test_schedule_local_ny_dst_holiday_early_close(self):
        for hour in (10,12,14):
            self.assertEqual(m.slot_at(NOW.replace(hour=hour)),str(hour))
        self.assertEqual(m.slot_at(NOW.replace(hour=16,minute=15)),"close")
        self.assertEqual(m.slot_at(NOW.replace(hour=16,minute=35)),"close")
        self.assertIsNone(m.slot_at(NOW.replace(hour=16,minute=36)))
        self.assertIsNone(m.slot_at(NOW.replace(hour=16,minute=2)))
        self.assertIsNone(m.slot_at(NOW.replace(hour=11)))
        self.assertIsNone(m.slot_at(NOW.replace(hour=13,minute=15)))
        self.assertIsNone(m.slot_at(NOW.replace(day=25)))
        self.assertIsNone(m.slot_at(NOW.replace(day=26)))
        early=NOW.replace(day=24,hour=13,minute=15)
        self.assertEqual(m.slot_at(early),"close")
        self.assertIsNone(m.slot_at(early.replace(hour=14)))
        actual_rank=NOW.replace(hour=16,minute=15,second=51)
        self.assertEqual(m.select_rank(snapshot(actual_rank,mode="close"),actual_rank)[0]["mode"],"close")
        summer=dt.datetime(2026,7,1,14,0,tzinfo=dt.timezone.utc)
        self.assertEqual(m.slot_at(summer),"10")
    def test_rank_only_verified_current_positive_cached(self):
        self.assertEqual(len(m.select_rank(snapshot(),NOW)),5)
        self.assertEqual(m.select_rank(snapshot(NOW-dt.timedelta(minutes=5)),NOW),[])
        for field,value in (("session_date","2026-12-29"),("stale",True),("sector_count",21),("market","kr")):
            self.assertEqual(m.select_rank(dict(snapshot(),**{field:value}),NOW),[])
        self.assertEqual(m.select_rank(snapshot(NOW.replace(hour=16,minute=3),mode="close"),NOW.replace(hour=16,minute=3))[0]["mode"],"close")
        self.assertEqual(m.select_rank(snapshot(NOW.replace(hour=15,minute=59),mode="close"),NOW.replace(hour=16,minute=3)),[])
        with patch.object(m,"read_r2_json",return_value=snapshot()) as read:
            self.assertEqual(m.get_rank(NOW),snapshot())
            read.assert_called_once_with(m.unified.KEY.format(market="us"))
    def test_shared_rank_refresh_only_once_and_only_if_cache_unverified(self):
        calls=[]
        def read(at):
            calls.append("read")
            return snapshot(at) if calls.count("read")>=3 else {}
        def refresh():
            calls.append("refresh")
            return {"ok":False}
        now,data=m.get_scheduled_rank(NOW,read=read,refresh=refresh,clock=lambda:NOW,sleeper=lambda _:None)
        self.assertEqual(calls,["read","refresh","read","read"])
        self.assertTrue(m.verified_rank(data,now))
        negative=snapshot(rates=(-1,-2,-3))
        m.get_scheduled_rank(NOW,read=lambda _:negative,refresh=lambda:self.fail("valid cache must not refresh"))
        self.assertEqual(len(m.select_rank(negative,NOW)),3)
    def test_close_retry_after_initial_incomplete_settlement_without_browser(self):
        start=NOW.replace(hour=16,minute=15)
        current=start
        cache={}
        attempts=[]
        def read(at):
            return cache
        def refresh():
            nonlocal cache
            attempts.append(current)
            if len(attempts)==1:
                raise RuntimeError("rank_http_503")
            # Simulate a shared rank builder started by the retry request.
            cache=snapshot(current,mode="close")
            return cache
        def sleep(seconds):
            nonlocal current
            current+=dt.timedelta(seconds=seconds)
        at,data=m.get_scheduled_rank(start,read=read,refresh=refresh,clock=lambda:current,sleeper=sleep)
        self.assertEqual(attempts,[start,start+dt.timedelta(seconds=120)])
        self.assertTrue(m.verified_rank(data,at))

    def test_close_missing_cache_stops_at_slot_boundary(self):
        current=NOW.replace(hour=16,minute=34)
        attempts=[]
        def sleep(seconds):
            nonlocal current
            current+=dt.timedelta(seconds=seconds)
        def refresh():
            attempts.append(current)
            return {"ok":False}
        at,data=m.get_scheduled_rank(current,read=lambda _: {},refresh=refresh,clock=lambda:current,sleeper=sleep)
        self.assertEqual(len(attempts),1)
        self.assertIsNone(m.slot_at(at))
        self.assertEqual(data,{})

    def test_gather_actual_bodies_current_session_distinct_us_evidence(self):
        sector=m.select_rank(snapshot(),NOW)[0]
        raw=[{"title":p["title"]+str(p["id"]),"url":p["url"],"published_at":NOW.isoformat()} for p in papers(sector)]
        raw.append({"title":"미국 기술주 상승 어제", "url":"https://old.example/a","published_at":(NOW-dt.timedelta(days=1)).isoformat()})
        def details(items,**kwargs):
            self.assertEqual(len(items),2)
            return [{"text":("미국 구리 광산 업종이 공급계약 확대에 상승했다. ")*12,"source":"article_or_main_paragraphs"} for _ in items]
        got=m.gather(sector,NOW,fetch=lambda *a,**k:raw,details=details)
        self.assertEqual(len(got),2)
        self.assertEqual(m.gather(sector,NOW,fetch=lambda *a,**k:raw,details=lambda *a,**k:[{"text":"snippet","source":"description"}]*2),[])
        self.assertFalse(m.market_evidence(sector,{"title":"한국 기술주 상승","body":"국내 기업만 상승했다."}))
    def test_run_dedup_new_event_and_keep_legacy(self):
        db={m.PUBLIC_KEY:{"ok":True,"version":1,"publication_enabled":True,"items":[
            {"market":"us","session_date":"2026-12-29","sector_code":"CIBR","keyword":"이전 원인 기사 상승","published_at":(NOW-dt.timedelta(hours=12)).isoformat(),"sources":[]} ]}}
        calls=[]
        def read(k):
            if k not in db:raise urllib.error.HTTPError(k,404,"missing",{},None)
            return copy.deepcopy(db[k])
        def write(v,k):db[k]=copy.deepcopy(v)
        def collect(s,now):return papers(s,"b" if now.hour==14 else "a") if s["rank"]==1 and not m.down(s) else []
        def model(s,p,n):
            calls.append((s["code"],n.hour))
            return answer(s,"새 수요 전망에 상승" if n.hour==14 else "공급계약 확대 기대에 상승")
        r=m.run(NOW,snapshot(),read=read,write=write,collect=collect,model=model,clock=lambda:NOW)
        self.assertEqual((r["calls"],r["published"]),(1,1))
        self.assertEqual(len(db[m.PUBLIC_KEY]["items"]),2)
        self.assertEqual(m.run(NOW,snapshot(),read=read,write=write,collect=collect,model=model)["status"],"already_started")
        n=NOW.replace(hour=12)
        self.assertEqual(m.run(n,snapshot(n),read=read,write=write,collect=collect,model=model,clock=lambda:n)["calls"],0)
        n=NOW.replace(hour=14)
        self.assertEqual(m.run(n,snapshot(n),read=read,write=write,collect=collect,model=model,clock=lambda:n)["published"],1)
        self.assertEqual(len(calls),2)
        self.assertEqual(len(db[m.PUBLIC_KEY]["items"]),3)
    def test_rate_limit_stops_and_max_six_with_spacing(self):
        for stopped in (True,False):
            db={};calls=[]
            def read(k):return copy.deepcopy(db.get(k))
            def write(v,k):db[k]=copy.deepcopy(v)
            def model(s,p,n):
                calls.append(s["code"])
                if stopped:raise urllib.error.HTTPError("groq",429,"rate limit",{},None)
                return answer(s)
            with patch.object(m.time,"sleep") as sleep:
                r=m.run(NOW,snapshot(rates=(3,2,1)),read=read,write=write,collect=lambda s,n:papers(s),model=model,clock=lambda:NOW)
            if stopped:
                self.assertEqual((r["status"],len(calls)),("provider_stop",1))
            else:
                self.assertEqual((r["calls"],r["published"],len(calls)),(6,6,6))
                self.assertEqual(sleep.call_count,5)
                self.assertTrue(all(c.args[0]>64 for c in sleep.call_args_list))
    def test_weak_evidence_and_rank(self):
        sector=m.select_rank(snapshot(),NOW)[2]
        self.assertEqual((sector["rank"],sector["change_pct"]),(1,-3))
        self.assertTrue(m.market_evidence(sector,papers(sector)[0]))
        self.assertIsNotNone(m.validated(answer(sector),sector,papers(sector),"10",NOW))
        self.assertIsNone(m.validated(dict(answer(sector),headline_keyword="수요 전망 개선으로 상승"),sector,papers(sector),"10",NOW))
        self.assertFalse(m.market_evidence(sector,{"title":"미국 "+sector["name"]+" 상승","body":"업종이 상승했다."}))
    def test_validation_sources_and_storage_scope(self):
        sector=m.select_rank(snapshot(),NOW)[0]
        self.assertIsNone(m.validated(dict(answer(sector),source_ids=[1]),sector,papers(sector),"10",NOW))
        self.assertIsNone(m.validated(answer(sector),sector,[dict(x,body="한국 업종의 별도 기사",title="한국 업종") for x in papers(sector)],"10",NOW))
        valid=m.validated(answer(sector),sector,papers(sector),"10",NOW)
        self.assertEqual(len(valid["lines"]),3)
        self.assertEqual(valid["market"],"us")
        self.assertEqual(valid["rank_mode"],"live")
        self.assertNotIn("tickers",valid)
        with patch.object(m.common,"private_upload") as store:
            with self.assertRaises(ValueError):m.write_sector_json({},"news/stocks/kr/SECTOR_WHY_UP.json")
            store.assert_not_called()
        with self.assertRaises(ValueError):m.write_public_sector({"ok":True,"version":1,"publication_enabled":True,"items":[{"market":"kr"}]})
if __name__=="__main__":unittest.main()
