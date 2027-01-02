"""No network/AI/R2 writes: source collection and single-article editing."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import us_beincrypto_ko as bic

NOW=dt.datetime(2027,1,2,12,0,tzinfo=dt.timezone.utc)
def article(nid,title,hours=1,provider="beincrypto",symbol=None):
    return {"id":nid,"title":title,"published":(NOW-dt.timedelta(hours=hours)).timestamp(),
            "storyPath":"/news/"+nid,"provider":{"id":provider},
            "relatedSymbols":[{"symbol":symbol}] if symbol else []}
def detail(row):
    return {**row,"astDescription":{"children":[{"text":"가상의 테스트 자료이며 구체적인 사실을 기록한 기사 본문입니다. "*12}]}}
def result(keyword="핵심 사건 요약"):
    # No AI classification metadata required.
    return {"id":1,"title":"독자적 기사 제목","lines":["검증용 기사 내용 요약."],"keyword":keyword}

class CollectorTest(unittest.TestCase):
    def test_all_provider_not_btc_only(self):
        rows=[article("one","이란 관련 국제 시장 소식",13),article("two","연준 금리 전망"),article("three","테슬라 인도량 증가"),
              article("four","리플 거래 증가"),article("stale","과거 기사",25),article("other","다른 출처",1,"reuters"),
              article("future","미래 기사",-1),article("one","이란 관련 국제 시장 소식",13)]
        self.assertEqual([x["nid"] for x in bic.select(rows,NOW)],["two","three","four","one"])
    def test_missing_body_link_and_identity_rejected(self):
        row=article("one","연준 금리 전망")
        r=bic.select([row],NOW)[0]
        self.assertIsNone(bic.prepare(r,{**row,"shortDescription":"기사 본문"*80}))
        self.assertIsNone(bic.prepare(r,detail({**row,"id":"other"})))
        self.assertIsNone(bic.prepare({**r,"url":""},detail({**row,"storyPath":"/other/"})))
        self.assertIsNotNone(bic.prepare(r,detail(row)))
    def test_source_category_without_ai_tags_or_ticker(self):
        cases=[("이란 관련 국제 시장 소식",("시장","국제"),[]),("연준 금리 전망",("시장","금리"),[]),
               ("테슬라 인도량 증가",("종목","실적"),["TSLA"]),("리플 거래 증가",("시장","가상자산"),[]),
               ("유럽 증시 상승",("시장","지수"),[])]
        with patch.object(bic,"source_tags",return_value={}):
            for title,pair,ticks in cases:
                raw=article("one",title)
                r=bic.prepare(bic.select([raw],NOW)[0],detail(raw))
                x=bic.build(r,result(),NOW)
                self.assertIsNotNone(x,title)
                self.assertEqual((x["main_category"],x["category"]),pair)
                self.assertEqual(x["tickers"],ticks)
                self.assertEqual(x["source_published_at"],r["published_at"])
                self.assertNotEqual(x["title"],x["keyword"])
            x=bic.build(r,result(""),NOW)
            self.assertEqual(x["keyword"],"");self.assertEqual(x["issues"],[])
    def test_pipeline_preserves_raw_and_no_fake_article(self):
        rows=[article("market","이란 관련 국제 시장 소식",1),article("stocks","테슬라 인도량 증가",3)]
        details={r["id"]:detail(r) for r in rows}
        emitted=[]
        with tempfile.TemporaryDirectory() as tmp,patch.object(bic,"source_tags",return_value={}):
            state=Path(tmp)/"state.json"
            args={"state_path":state,"list_fetcher":lambda:rows,"detail_fetcher":details.__getitem__,"uploader":emitted.append}
            r=bic.run(NOW,**args,analyzer=lambda *_:[])
            self.assertEqual(r["status"],"invalid_output");self.assertEqual(emitted,[])
            saved=json.loads(state.read_text())
            self.assertEqual(len(saved["source_pending"]),2)
            self.assertTrue(any(x["status"]=="ai_invalid" and x["article"]["url"] for x in saved["source_pending"].values()))
            r=bic.run(NOW+dt.timedelta(minutes=6),**args,analyzer=lambda *_:[result()])
            self.assertEqual(r["new"],1)
            self.assertEqual(emitted[-1]["items"][0]["category"],"국제")
            r=bic.run(NOW+dt.timedelta(minutes=12),**args,analyzer=lambda *_:[result()])
            self.assertEqual(r["new"],1)
            self.assertEqual(len(emitted[-1]["items"]),2)
            again=bic.run(NOW+dt.timedelta(minutes=18),**args,analyzer=lambda *_:self.fail("repeat"))
            self.assertEqual(again["status"],"no_ready_body")
            bic.run(NOW+dt.timedelta(hours=25),**args,analyzer=lambda *_:self.fail("stale"))
            self.assertEqual(emitted[-1]["items"],[])
if __name__=="__main__":unittest.main()
