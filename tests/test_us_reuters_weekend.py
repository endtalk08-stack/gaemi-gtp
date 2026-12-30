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

    def test_source_code_classifies_rejected_examples_without_model_labels(self):
        samples=[
            ("아바쿠스 글로벌 매니지먼트, 회계 오류 공시 후 주가 급락", "", ("종목","재무")),
            ("RBC, 아레스 제안 상회 가능성 낮다며 XPLR 인프라 투자의견 하향", "", ("종목","투자의견")),
            ("미국, 일부 코로나19 의료기기에 대한 긴급사용승인 종료", "", ("시장","정책")),
            ("미국의 쿠바 공격에 이미 격동적인 한 해를 보내던 크루즈 선사들 주가 하락", "", ("업종","업종")),
            ("미 FDA, 코로나19 의료기기에 대한 모든 긴급사용승인 종료", "", ("시장","정책")),
            ("데이브, 텔로스, 울타 뷰티", "증권사 애널리스트가 이들 기업의 목표 주가를 조정했다.", ("종목","투자의견")),
            ("미국 판사, SEC 합의에 따라 조성된 머스크·테슬라 기금 폐쇄", "", ("종목","법률")),
            ("AI 칩 법안 우려 불구 中 국영 업체들, 미국산 대두 대량 매입", "", ("시장","원자재")),
            ('NHTSA "닛산, 후방 카메라 결함으로 미국서 19만6,000대 이상 리콜"', "", ("종목","제품")),
            ("미국, 테슬라 도어 핸들 조사 대상 차량을 370만 대로 확대", "", ("종목","법률")),
            ("윙클보스 쌍둥이가 100만 주 넘게 매입하자 제미나이 주가 급등", "", ("종목","수급")),
            ("아이온큐, S&P 미드캡 400 지수 편입 발표에 주가 상승", "", ("종목","수급")),
            ("중국 반도체 법안·쿠바 공습에 시장 흔들리며 월가 하락", "", ("시장","지수")),
        ]
        for title,body,pair in samples:
            with self.subTest(title=title):
                x={"publish":True,"title":title,"keyword":"핵심 이슈","lines":["기사 내용."],
                   "main_category":"시장","category":"시장"}
                before={k:x[k] for k in ("title","keyword","lines")}
                self.assertEqual(r.classify_generated(x,{"headline":title,"body":body}),"private_ready")
                self.assertEqual((x["main_category"],x["category"]),pair)
                self.assertEqual({k:x[k] for k in before},before)
                self.assertTrue(r.valid(x))

    def test_unknown_and_missing_content_remain_in_review(self):
        x={"publish":True,"title":"알 수 없는 기사","keyword":"핵심 이슈","lines":["기사 내용."],
           "main_category":"종목","category":"경영"}
        self.assertEqual(r.classify_generated(x,{"headline":"미확인 뉴스","tickers":["TSLA"]}),"needs_classification")
        self.assertNotIn("category",x)
        self.assertEqual(x["lines"],["기사 내용."])
        missing={**x,"keyword":""}
        self.assertEqual(r.classify_generated(missing,{"headline":"월가 하락 마감"}),"needs_editorial_review")
        self.assertEqual(missing["category"],"지수")
        declined={**x,"publish":False}
        self.assertEqual(r.classify_generated(declined,{"headline":"월가 하락 마감"}),"rejected")

    def test_prompt_no_longer_requests_main_or_subcategory(self):
        self.assertNotIn('"main_category":',r.PROMPT)
        self.assertNotIn('"category":',r.PROMPT)
        self.assertIn('"keyword"',r.PROMPT)

    def test_source_lead_and_code_rules_preserve_previously_valid_market_stories(self):
        samples=[
            ("미국의 쿠바 공습 후 세계 증시 압박, 달러 상승","",("시장","지수")),
            ("호주의 NEXTDC, 경영권 프리미엄 부재 이유로 굿맨-디지털 리얼티 제안 거부","",("종목","인수합병")),
            ("2027년 앞두고 美 증시 강세장에 드리우는 먹구름","",("시장","지수")),
            ("2027년 글로벌 머니마켓 좌우할 세 가지 요인","",("시장","금리")),
            ("연준, 독립 전쟁에서 승리했지만 비난은 계속 이어진다","",("시장","금리")),
            ("미군의 공습 이후 항공사들, 쿠바행 항공편 운항 중단","",("업종","업종")),
            ("미국 주식 선물 하락, 수익률 급등","",("시장","지수")),
            ("캐나다 뉴 스트라투스 에너지, 베네수엘라 석유 계약 2건에서 지분 과반 확보","",("종목","계약")),
            ("반도체주, AI 관련주, 아바쿠스 글로벌","월요일 미국 주요 주가지수는 하락했다.\n\n기업별 뉴스가 이어졌다.",("시장","지수")),
            ("아이온큐","화요일 미국 주식 지수 선물은 소폭 하락했다.\n\n** 아이온큐 :\n\nBUZZ - S&P MidCap 400 편입 발표에 힘입어 상승",("종목","수급")),
            ("아이온큐, 제미나이 스페이스 스테이션","** 아이온큐 :\nBUZZ - S&P MidCap 400 편입 발표에 상승\n\n** 제미나이 :\nBUZZ - 윙클보스 쌍둥이가 100만 주 이상 매수한 뒤 급등",("종목","수급")),
            ("구글, 테스트 환경 침해로 공격자가 제미나이 AI 모델 2종의 코드를 탈취했다고 밝혀","",("종목","경영")),
            ("이탈리아 - 12월 29일 주목할 요인","다음 요인들이 화요일 이탈리아 시장에 영향을 미칠 수 있다.",None),
        ]
        for title,body,expected in samples:
            with self.subTest(title=title):
                self.assertEqual(r.classify_reuters({"headline":title,"body":body}),expected)
