import copy
import datetime as dt
import unittest
from unittest.mock import patch
import urllib.error
from backend import kr_sector_why_up as m
from backend.providers import broadcast_etf_ranks as ranks

NOW=dt.datetime(2026,12,30,10,1,tzinfo=ranks.KST)
def snapshot(now=NOW):
    source=iter((r["code"],r["name"]) for r in m.unified.load_registry()["markets"]["kr"])
    rows=[]
    for i in range(6):
        code,name=next(source)
        rows.append({"code":code,"name":name,"rank":[1,2,3,33,32,31][i],"change_pct":[2,1,-.3,-3,-2,-1][i],
            "stocks":[]})
    return {"ok":True,"market":"kr","source":m.unified.SOURCE,"mode":"live","session_date":"2026-12-30","stale":False,
        "members_partial":True,"sector_count":33,"valid_count":33,"member_selection":m.unified.MEMBER_SELECTION,"valid_until_ms":int((now+dt.timedelta(hours=2)).timestamp()*1000),"as_of":now.isoformat(),"fetched_at":now.isoformat(),"items":rows[:3],"weak_items":rows[3:]}

class TestSector(unittest.TestCase):
    def test_slots(self):
        for hour in m.SLOTS:self.assertEqual(m.slot_at(NOW.replace(hour=hour)),f"{hour:02d}")
        self.assertEqual(m.slot_at(NOW.replace(hour=15,minute=30)),"close")
        self.assertIsNone(m.slot_at(NOW.replace(hour=11)))
        self.assertIsNone(m.slot_at(NOW.replace(day=31)))
    def test_rank(self):
        self.assertEqual(len(m.select_rank(snapshot(),NOW)),5)
        d=snapshot();d["session_date"]="2026-12-29"
        self.assertEqual(m.select_rank(d,NOW),[])
        self.assertEqual(m.select_rank(snapshot(NOW-dt.timedelta(minutes=4)),NOW),[])
    def test_storage_routes(self):
        key="private/broadcast-popular/kr-sector-why-up-2026-12-30.json"
        state={"version":1,"day":"2026-12-30","slots":{},"attempted":{}}
        public={"ok":True,"version":1,"publication_enabled":True,"items":[]}
        with patch.object(m.common,"private_upload") as private, patch.object(m,"write_public_sector") as published:
            m.write_sector_json(state,key)
            private.assert_called_once_with(state,key)
            published.assert_not_called()
            m.write_sector_json(public,m.PUBLIC_KEY)
            published.assert_called_once_with(public)
            for bad in ("private/broadcast-popular/kr.json","private/broadcast-popular/kr-sector-why-up-2026-12-29.json","news/stocks/us/SECTOR_WHY_UP.json"):
                with self.assertRaises(ValueError):m.write_sector_json(state,bad)
            self.assertEqual(private.call_count,1)
            self.assertEqual(published.call_count,1)
        self.assertIs(m.run.__kwdefaults__["write"],m.write_sector_json)
    def test_public_writer_rejects_invalid_payload(self):
        invalid = {"ok":True,"version":1,"publication_enabled":True,"items":[{"market":"us","id":"us-sector-why-up-1"}]}
        with self.assertRaises(ValueError):m.write_sector_json(invalid,m.PUBLIC_KEY)
        with self.assertRaises(ValueError):m.write_sector_json({"items":[]},m.PUBLIC_KEY)
    def test_publish_dedupe_and_no_body(self):
        db={};calls=[]
        def read(k):
            if k not in db:raise urllib.error.HTTPError(k,404,"missing",{},None)
            return copy.deepcopy(db[k])
        def write(v,k):db[k]=copy.deepcopy(v)
        def collector(s,now):
            if s["rank"]!=1 or m.down(s):return []
            return [{"id":1,"title":"업종 보도 1","body":"실제 기사", "url":"https://a.example/one"},
                    {"id":2,"title":"업종 보도 2","body":"실제 기사", "url":"https://b.example/two"}]
        def model(s,p,n):calls.append(s["rank"]);return {"kind":"news","title":"반도체 업종 공급 확대로 강세","headline_keyword":"공급 확대 기대에 상승","lines":["반도체 수요 확대 기대가 주가에 반영됐다.","관련 기업 투자 개선 기대가 확산됐다.","공급 계약 규모 확대가 투자 기대를 뒷받침했다."],"source_ids":[1,2]}
        r=m.run(NOW,snapshot(),read=read,write=write,collect=collector,model=model,clock=lambda:NOW)
        self.assertEqual((r["calls"],r["published"],calls),(1,1,[1]))
        self.assertEqual(len(db[m.PUBLIC_KEY]["items"]),1)
        self.assertEqual(m.run(NOW,snapshot(),read=read,write=write,collect=collector,model=model,clock=lambda:NOW)["status"],"already_started")
        n=NOW.replace(hour=12)
        r=m.run(n,snapshot(n),read=read,write=write,collect=collector,model=model,clock=lambda:n)
        self.assertEqual(r["calls"],0)
    def test_weak_rank_and_validation(self):
        selected=m.select_rank(snapshot(),NOW)
        self.assertEqual([(s["rank"],s["change_pct"]) for s in selected],[(1,2),(2,1),(1,-3),(2,-2),(3,-1)])
        s=selected[2]
        papers=[{"id":i,"title":"약세 원인","url":f"https://{i}.example/a"} for i in (1,2)]
        answer={"kind":"news","title":"업종 수요 전망 악화","headline_keyword":"수요 전망 악화로 하락","lines":["수요 전망이 악화됐다."],"source_ids":[1,2]}
        self.assertIsNotNone(m.validated(answer,s,papers,"10",NOW))
        self.assertIsNone(m.validated(dict(answer,headline_keyword="수요 전망 개선으로 상승"),s,papers,"10",NOW))
        self.assertIn("왜 떨어졌는지",m.prompt_for(s))
    def test_reject_single_source(self):
        self.assertIsNone(m.validated({"kind":"news","title":"반도체 업종 투자 확대","headline_keyword":"투자 확대 기대 상승","lines":["기사","기사"],"source_ids":[1]},m.select_rank(snapshot(),NOW)[0],[{"id":1,"title":"a","url":"https://a.example"}],"10",NOW))

if __name__=="__main__":unittest.main()
