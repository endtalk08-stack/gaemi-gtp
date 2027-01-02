"""No network/AI/R2 writes: fixtures test provider-wide collection and publication shape."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import us_beincrypto_ko as bic

NOW=dt.datetime(2027,1,2,12,0,tzinfo=dt.timezone.utc)
def article(nid,title,hours=1,provider="beincrypto",symbol="NASDAQ:TSLA"):
    return {"id":nid,"title":title,"published":(NOW-dt.timedelta(hours=hours)).timestamp(),
            "storyPath":"/news/"+nid,"provider":{"id":provider},"relatedSymbols":[{"symbol":symbol}]}
def detail(row,body=None):
    return {**row,"astDescription":{"children":[{"text":body or ("가상의 검증용 기사 본문으로 충분한 구체적 사실을 포함합니다. "*12)}]}}
def result(i,main,sub,ticks=None,keyword="주요시장 변동 원인"):
    return {"id":i,"title":"시장 기사 요약 제목","lines":["검증용 기사 내용 요약."],"keyword":keyword,
            "main_category":main,"category":sub,"tickers":ticks or [],"markets":[],"related_sectors":[],"related_themes":[]}

class CollectorTest(unittest.TestCase):
    def test_all_provider_not_btc_only(self):
        rows=[article("one","이란 관련 국제 시장 소식",13),article("two","연준 금리 전망"),article("three","테슬라 차량 인도량"),
              article("four","리플 거래 증가"),article("stale","과거 기사",25),article("other","다른 출처",1,"reuters"),
              article("future","미래 기사",-1),article("one","이란 관련 국제 시장 소식",13)]
        self.assertEqual([x["nid"] for x in bic.select(rows,NOW)],["one","two","three","four"])
    def test_missing_body_link_and_identity_rejected(self):
        row=article("one","연준 금리 전망")
        r=bic.select([row],NOW)[0]
        self.assertIsNone(bic.prepare(r,{**row,"shortDescription":"기사 본문"*80}))
        self.assertIsNone(bic.prepare(r,detail({**row,"id":"other"})))
        self.assertIsNone(bic.prepare({**r,"url":""},detail({**row,"storyPath":"/other/"})))
        self.assertIsNotNone(bic.prepare(r,detail(row)))
    def test_build_preserves_categories_and_distinct_keyword(self):
        r=bic.select([article("one","테슬라 차량 인도량")],NOW)[0]
        r["tickers"]=["TSLA"];r=bic.prepare(r,detail(article("one","테슬라 차량 인도량")))
        with patch.object(bic,"article_related_fields",return_value={}):
            for i,(main,sub) in enumerate([("시장","국제"),("시장","금리"),("시장","가상자산"),("종목","실적"),("섹터","섹터")],1):
                x=bic.build(r,result(i,main,sub,["TSLA","HOOD"]),NOW)
                self.assertEqual((x["main_category"],x["category"]),(main,sub))
                self.assertEqual(x["tickers"],["TSLA"] if main=="종목" else [])
                self.assertEqual(x["source_published_at"],r["published_at"])
                self.assertNotEqual(x["title"],x["keyword"])
            x=bic.build(r,result(1,"시장","국제",keyword=""),NOW)
            self.assertEqual(x["keyword"],"");self.assertEqual(x["issues"],[])
            self.assertIsNone(bic.build(r,result(1,"시장","실적"),NOW))
    def test_pipeline_and_source_expiry(self):
        rows=[article("market","이란 관련 국제 시장 소식",13),article("stocks","테슬라 차량 인도량",3),
              article("sector","자동차 업계 실적",2),article("crypto","리플 거래 증가",1)]
        d={r["id"]:detail(r) for r in rows}
        emitted=[]
        classes=[("시장","국제"),("종목","실적"),("섹터","섹터"),("시장","가상자산")]
        def analyzer(prepared,now):
            self.assertEqual([x["nid"] for x in prepared],["market","stocks","sector","crypto"])
            return [result(i,*pair) for i,pair in enumerate(classes,1)]
        with tempfile.TemporaryDirectory() as tmp,patch.object(bic,"article_related_fields",return_value={}):
            state=Path(tmp)/"state.json"
            r=bic.run(NOW,state_path=state,list_fetcher=lambda:rows,detail_fetcher=d.__getitem__,analyzer=analyzer,uploader=emitted.append)
            self.assertEqual(r["new"],4)
            self.assertEqual({(x["main_category"],x["category"]) for x in emitted[-1]["items"]},set(classes))
            again=bic.run(NOW+dt.timedelta(minutes=6),state_path=state,list_fetcher=lambda:rows,detail_fetcher=d.__getitem__,analyzer=lambda *_:self.fail("repeat"),uploader=emitted.append)
            self.assertEqual(again["status"],"no_ready_body")
            expired=bic.run(NOW+dt.timedelta(hours=25),state_path=state,list_fetcher=lambda:rows,detail_fetcher=d.__getitem__,analyzer=lambda *_:self.fail("stale"),uploader=emitted.append)
            self.assertEqual(emitted[-1]["items"],[])
if __name__=="__main__":unittest.main()
