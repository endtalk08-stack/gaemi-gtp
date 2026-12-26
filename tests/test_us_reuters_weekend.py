import unittest, time, json
from collections import Counter
from backend import us_reuters_weekend as r
from backend import us_alpaca_private as p

class ReutersWeekendTest(unittest.TestCase):
    def test_us_market_filter_no_symbol_or_asset_type(self):
        db=p.connect_db(":memory:")
        calls=[]
        def get(path, params):
            calls.append((path, params))
            return {"items":[]}
        r.collect(db,time.time(),Counter(),get)
        self.assertEqual(calls,[("",{"provider":"reuters","lang":"ko","market_country":"US","paginate":"true","limit":200})])

    def test_no_body_no_ai_queue(self):
        db=p.connect_db(":memory:")
        row={"id":"test","title":"뉴스","published":time.time(),"relatedSymbols":[]}
        path={"type":"root","children":[{"type":"p","children":["-- 출처 링크: https://example.com"]},{"type":"p","children":["-- 참고: 로이터는 이 기사를 확인하지 않았으며, 그 정확성을 보증하지 않는다"]},{"type":"disclaimer","children":["면책"]}]}
        calls=[]
        def get(*args):
            calls.append(args)
            return {"id":"test","astDescription":path}
        stats=Counter()
        r.queue(db,row,time.time(),stats,get);r.queue(db,row,time.time(),stats,get)
        self.assertEqual(stats["no_body"],1)
        self.assertEqual(len(calls),1)
        self.assertEqual(db.execute("SELECT status FROM news").fetchone()[0],"no_body")
    def test_crypto_and_market_body_without_ticker(self):
        db=p.connect_db(":memory:");now=time.time();stats=Counter()
        row={"id":"btc","title":"비트코인 시장","published":now,"relatedSymbols":[{"symbol":"BINANCE:BTCUSDT"}]}
        r.queue(db,row,now,stats,lambda *_:{"id":"btc","astDescription":{"type":"root","children":[{"type":"p","children":["비트코인이 반등했다."]}]}})
        x={"publish":True,"main_category":"시장","category":"가상자산","title":"비트코인 반등","keyword":"비트코인 반등","markets":["비트코인"],"lines":["비트코인이 반등했다."]}
        db.execute("UPDATE news SET status='private_ready',result=?,analyzed_at=?",(json.dumps(x),now))
        f=r.feed(db,now)["items"][0]
        self.assertEqual(f["category"],"가상자산");self.assertEqual(f["tickers"],[]);self.assertEqual(f["markets"],["비트코인"])
    def test_limits_and_seeds(self):
        db=p.connect_db(":memory:");now=time.time()
        self.assertIsNotNone(r.reserve(db,1000,now))
        self.assertIsNone(r.reserve(db,1000,now+10))
        db.execute("UPDATE usage SET actual=159500");db.commit()
        self.assertIsNone(r.reserve(db,1000,now+70))
        self.assertEqual(len(r.APPROVED),2)
        self.assertTrue(all(r.valid(s["result"]) for s in r.APPROVED))

    def test_old_queue_requires_us_list_id(self):
        db=p.connect_db(":memory:");now=time.time()
        db.execute("INSERT INTO news(id,title,created,status,input) VALUES(?,?,?,?,?)",("old","기사",now,"scope_pending",json.dumps({"body":"기사 본문"})))
        db.commit()
        r.queue(db,{"id":"old","title":"기사","published":now},now,Counter(),lambda *_:self.fail("detail requery"))
        self.assertEqual(db.execute("SELECT status FROM news").fetchone()[0],"queued")

    def test_same_reuters_update(self):
        self.assertTrue(r.same_event("일본 알루미늄 구매사, 1분기 프리미엄 톤당 125달러로 합의",["AA"],"일본 알루미늄 구매업체, 1~3월 프리미엄 톤당 125달러로 51% 인하 합의",["AA"]))
        self.assertFalse(r.same_event("일본 알루미늄 구매사, 1분기 프리미엄 톤당 125달러로 합의",["AA"],"일본 알루미늄 프리미엄 톤당 200달러",["AA"]))
