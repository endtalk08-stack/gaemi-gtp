import io,json,time,tempfile,unittest
from pathlib import Path
from backend import us_earnings_calls as job
from backend import us_alpaca_private as alpaca

class EarningsCallTests(unittest.TestCase):
    def test_top100_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"rank.json"
            path.write_text(json.dumps({"items":[{"rank":i,"symbol":f"STK{i}","name":f"종목{i}"} for i in range(1,101)]}))
            names=job.top100(path)
            self.assertEqual(len(names),100)
            self.assertIn("STK100",names)
            self.assertNotIn("STK101",names)
    def test_collect_real_types_and_no_unrelated_news(self):
        now=time.time()
        ids=[job.SUMMARY_ID+"1:0",job.SUMMARY_ID+"2:0",job.LIVE_ID+"3:0",job.SUMMARY_ID+"4:0"]
        rows=[{"id":i,"title":"MU Q1 Earnings Call Is Live" if n==2 else "sample", "published":now-10,
               "relatedSymbols":[{"symbol":"NASDAQ:XYZ" if n==3 else "NASDAQ:MU"}],
               "provider":{"id":"tradingview" if n==2 else "quartr"},"storyPath":"/news/example/"}
              for n,i in enumerate(ids)]
        calls=[]
        def get(path="",params=None):
            calls.append((path,params))
            if not path:return {"items":[r for r in rows if r["provider"]["id"]==params["provider"]]}
            import urllib.parse
            ident=urllib.parse.unquote(path[1:])
            return {"id":ident,"provider":{"id":"tradingview" if ident==ids[2] else "quartr"},
                "tags":[{"args":[{"id":"section","value":"strategy_business_products" if ident==ids[1] else "earnings_calls"}]}],
                "astDescription":[{"type":"p","children":["Revenue increased amid strong memory demand. Management expects further growth."]},
                                  {"type":"p","children":["Based on"]}]}
        state=job.blank();stats=job.collect(state,{"MU":"마이크론"},now,get)
        self.assertEqual(stats["queued"],1)
        self.assertEqual(stats["start"],1)
        self.assertEqual(stats["excluded"],1)
        self.assertEqual(len(state["pending"]),1)
        self.assertNotIn("Based on",state["pending"][0]["body"])
        self.assertEqual(state["events"][0]["title"],"마이크론 어닝콜 시작 알림")
        self.assertEqual(state["events"][0]["time"],job.iso(now-10))
        self.assertEqual([q["provider"] for path,q in calls if not path],["quartr","tradingview"])
        repeat=job.collect(state,{"MU":"마이크론"},now,get)
        self.assertEqual(repeat["queued"],0)
        self.assertEqual(repeat["start"],0)
    def test_shared_model_and_ledger(self):
        db=alpaca.connect_db(":memory:")
        now=time.time()
        row={"name":"마이크론","body":"Revenue rose 22 percent, with strong demand.","id":"test","ticker":"MU","created":now-5,"url":"","fingerprint":"x"}
        sent=[]
        def opener(req,timeout):
            sent.append(json.loads(req.data))
            return io.BytesIO(json.dumps({"usage":{"total_tokens":400},"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"title":"마이크론 매출 증가","body":"마이크론 매출이 강한 수요에 힘입어 22% 증가했다.","keyword":"매출 증가"})}}]}).encode())
        result=job.request_translation(row,"fake",db,now,opener)
        self.assertEqual(result["category"],"어닝콜")
        self.assertEqual(result["provider"],"Quartr")
        self.assertEqual(sent[0]["model"],alpaca.MODEL)
        self.assertEqual(db.execute("SELECT actual FROM usage").fetchone()[0],400)
        self.assertIsNone(job.request_translation(row,"fake",db,now+1,opener))
        self.assertEqual(len(sent),1)
        self.assertNotIn("company_profiles",result)
if __name__=="__main__":unittest.main()
