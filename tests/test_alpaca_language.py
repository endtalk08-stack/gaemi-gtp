"""Korean editorial output only; keep verified English product identifiers."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from collections import Counter
from backend import us_alpaca_private as private, us_alpaca_public_export as export

BAD={'id':1,'title':'JPMorgan, Siltronic Voting Rights 5.05% Reached','keyword':'Siltronic Voting Rights 5.05% Reached','lines':['JPMorgan Chase & Co. has filed a regulatory disclosure regarding its voting rights in the German semiconductor company Siltronic AG.'],'category':'경영','publish':True}
GOOD={'id':1,'title':'JP모건, 실트로닉 의결권 5.05% 도달','keyword':'실트로닉 의결권 5.05% 도달','lines':['JP모건이 독일 반도체 기업 Siltronic AG의 의결권 보유 내역을 공시했다.','의결권과 금융상품을 합한 지분율은 5.05%다.'],'category':'경영','publish':True}

class FakeResponse:
    headers={}
    def __init__(self,result): self.data=json.dumps({'usage':{'total_tokens':100},'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'items':[result]})}}]}).encode()
    def read(self): return self.data
    def __enter__(self): return self
    def __exit__(self,*a): pass

class TestLanguage(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.path=Path(self.temp.name)/'pilot.sqlite3'; self.db=private.connect_db(self.path)
        self.now=dt.datetime.now(dt.timezone.utc).timestamp()
        self.inp={'ticker':'JPM','tickers':['JPM'],'name':'JP모건','headline':BAD['title'],'summary':'Original source content','body':'Original source body','scope':'turnover_top100'}
    def tearDown(self): self.db.close();self.temp.cleanup()
    def put(self,ident,state,result):
        self.db.execute('INSERT INTO news(id,fingerprint,source_url,created,ticker,title,status,input,result) VALUES(?,?,?,?,?,?,?,?,?)',(ident,ident,'https://example.test/'+ident,self.now-5,'JPM',BAD['title'],state,json.dumps(self.inp),json.dumps(result)));self.db.commit()
    def test_reject_bad_and_keep_names(self):
        self.assertFalse(export.korean_article(BAD['title'],BAD['lines'],BAD['keyword']))
        self.assertTrue(export.korean_article(GOOD['title'],GOOD['lines'],GOOD['keyword']))
        self.assertTrue(export.korean_article('NXP, CES에서 레이더 기술 실증',['NXP의 R&S AREG800A 기술을 CES에서 소개했다.'],'NXP 레이더 기술 실증'))
        self.assertFalse(export.korean_article(GOOD['title'],GOOD['lines']+BAD['lines'],GOOD['keyword']))
    def test_export_and_recover_existing(self):
        self.put('bad','private_ready',BAD); self.put('good','private_ready',GOOD)
        self.assertEqual([i['title'] for i in export.build_feed(self.path)['items']],[GOOD['title']])
        self.assertEqual(private.requeue_untranslated(self.db,self.now),1)
        self.assertEqual(private.requeue_untranslated(self.db,self.now),0)
        self.assertEqual(dict(self.db.execute('SELECT id,status FROM news')),{'bad':'queued','good':'private_ready'})
        self.assertEqual(json.loads(self.db.execute('SELECT result FROM news WHERE id="bad"').fetchone()[0])['title'],BAD['title'])
    def test_retries_once_and_does_not_publish_english(self):
        self.put('new','queued',{})
        with patch.object(private,'ranking',return_value={'JPM':'JP모건'}), patch.object(private,'own_news',return_value=[]), patch.object(private,'request_payload',return_value=(b'{}',b'{}',{})), patch.object(private,'normalize_taxonomy'), patch.object(private.urllib.request,'urlopen',side_effect=lambda *a,**k: FakeResponse(BAD)):
            private.process(self.db,'test-key',Counter())
            self.assertEqual(self.db.execute('SELECT status FROM news WHERE id="new"').fetchone()[0],'queued')
            self.db.execute('UPDATE usage SET at=0');self.db.commit()
            private.process(self.db,'test-key',Counter())
            self.assertEqual(self.db.execute('SELECT status FROM news WHERE id="new"').fetchone()[0],'review_language')
            self.assertEqual(export.build_feed(self.path)['items'],[])

if __name__=='__main__':unittest.main()
