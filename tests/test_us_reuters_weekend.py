import unittest, time, json
from collections import Counter
from backend import us_reuters_weekend as r
from backend import us_alpaca_private as p

class ReutersWeekendTest(unittest.TestCase):
    def test_global_market_list_no_country_symbol_or_asset_type(self):
        db=p.connect_db(":memory:")
        calls=[]
        def get(path, params):
            calls.append((path, params))
            return {"items":[]}
        r.collect(db,time.time(),Counter(),get,scope_loader=lambda now:{})
        self.assertEqual(calls,[("",{"provider":"reuters","lang":"ko","paginate":"true","limit":200})])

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
        row={"id":"btc","title":"비트코인 반등","published":now,"relatedSymbols":[{"symbol":"BINANCE:BTCUSDT"}]}
        r.queue(db,row,now,stats,lambda *_:{"id":"btc","astDescription":{"type":"root","children":[{"type":"p","children":["비트코인이 반등했다."]}]}})
        x={"publish":True,"main_category":"시장","category":"가상자산","title":"비트코인 반등","keyword":"비트코인 반등","markets":["비트코인"],"lines":["비트코인이 반등했다."]}
        db.execute("UPDATE news SET status='private_ready',result=?,analyzed_at=?",(json.dumps(x),now))
        f=r.feed(db,now)["items"][0]
        self.assertEqual(f["category"],"가상자산");self.assertEqual(f["tickers"],[]);self.assertEqual(f["markets"],["비트코인"])
    def test_six_hour_source_age_excludes_old_and_boundary_even_if_analyzed_now(self):
        from unittest.mock import patch
        now=max(time.time(),r.RESUME_AFTER+1);db=p.connect_db(":memory:");quota=p.connect_db(":memory:")
        self.assertEqual(r.SOURCE_MAX_AGE,21600)
        for ident,age in [("old",21601),("boundary",21600)]:
            r.queue(db,{"id":ident,"title":"비트코인 반등","published":now-age},now,Counter(),lambda *_:self.fail("expired source must not fetch"))
        self.assertEqual(db.execute("SELECT count(*) FROM news").fetchone()[0],0)
        for ident,age,title in [("old",21601,"비트코인 반등"),("boundary",21600,"비트코인 급등"),("fresh",21599,"비트코인 상승")]:
            inp={"headline":title,"body":"비트코인이 상승했다.","tickers":[]}
            out={"publish":True,"title":title,"keyword":"비트코인 상승","lines":["비트코인이 상승했다."],"markets":["비트코인"]}
            db.execute("INSERT INTO news(id,created,title,status,input,result,analyzed_at,source_url) VALUES(?,?,?,?,?,?,?,?)",(ident,now-age,title,"private_ready",json.dumps(inp),json.dumps(out),now,""))
        self.assertEqual([a["title"] for a in r.feed(db,now)["items"]],["비트코인 상승"])
        db.execute("UPDATE news SET status='queued' WHERE id != 'fresh'")
        db.commit()
        with patch.object(r,"time") as clock,patch.object(r,"reserve",side_effect=AssertionError("expired source must not consume quota")):
            clock.time.return_value=now
            r.process(db,quota,"not-used",Counter())
        self.assertEqual(db.execute("SELECT count(*) FROM usage").fetchone()[0],0)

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
        db.execute("INSERT INTO news(id,title,created,status,input) VALUES(?,?,?,?,?)",("old","나스닥 하락 마감",now,"scope_pending",json.dumps({"headline":"나스닥 하락 마감","body":"기사 본문"})))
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
            ("아이온큐, S&P 미드캡 400 지수 편입 발표에 주가 상승", "", ("종목","일정")),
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
        self.assertEqual(r.classify_generated(missing,{"headline":"월가 하락 마감"}),"private_ready")
        self.assertEqual(r.classify_generated({**missing,"lines":[]},{"headline":"월가 하락 마감"}),"needs_editorial_review")
        self.assertEqual(missing["category"],"지수")
        declined={**x,"publish":False}
        self.assertEqual(r.classify_generated(declined,{"headline":"월가 하락 마감"}),"private_ready")
        declined_stock={**declined,"publish":False}
        self.assertEqual(r.classify_generated(declined_stock,{"headline":"애플 신제품 공개"}),"rejected")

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
            ("아이온큐","화요일 미국 주식 지수 선물은 소폭 하락했다.\n\n** 아이온큐 :\n\nBUZZ - S&P MidCap 400 편입 발표에 힘입어 상승",("종목","일정")),
            ("아이온큐, 제미나이 스페이스 스테이션","** 아이온큐 :\nBUZZ - S&P MidCap 400 편입 발표에 상승\n\n** 제미나이 :\nBUZZ - 윙클보스 쌍둥이가 100만 주 이상 매수한 뒤 급등",None),
            ("구글, 테스트 환경 침해로 공격자가 제미나이 AI 모델 2종의 코드를 탈취했다고 밝혀","",("종목","경영")),
            ("이탈리아 - 12월 29일 주목할 요인","다음 요인들이 화요일 이탈리아 시장에 영향을 미칠 수 있다.",None),
        ]
        for title,body,expected in samples:
            with self.subTest(title=title):
                self.assertEqual(r.classify_reuters({"headline":title,"body":body}),expected)

    def test_top30_exact_company_rank_and_title_identity(self):
        data={"data":[{"symbol":"NASDAQ:"+("AAPL" if i==1 else "X%02d"%i),
                        "type":"stock","marketcap":10000-i,"description":"Apple Inc." if i==1 else "Company "+str(i)} for i in range(1,31)]}
        scope=r.build_top30(data)
        self.assertEqual(len(scope),30)
        self.assertEqual(r.verified_stock_symbols("애플 신제품 공개",["AAPL","MSFT"],scope),["AAPL"])
        self.assertEqual(r.verified_stock_symbols("코인베이스 사업 관련 법원 판결",["AAPL","MSFT"],scope),[])
        self.assertEqual(r.verified_stock_symbols("달러 강세",["AAPL"],scope),[])
        with self.assertRaises(ValueError):r.build_top30({"data":data["data"][:-1]})

    def test_top30_list_request_and_exclusion_before_model(self):
        now=time.time();db=p.connect_db(":memory:");stats=Counter()
        data={"data":[{"symbol":"NASDAQ:"+("AAPL" if i==1 else "X%02d"%i),
                        "type":"stock","marketcap":10000-i,"description":"Apple Inc." if i==1 else "Company "+str(i)} for i in range(1,31)]}
        scope=r.build_top30(data)
        list_calls=[];detail_calls=[]
        def row(id,title,symbol):
            return {"id":id,"title":title,"published":now,"provider":{"id":"reuters"},"relatedSymbols":[{"symbol":symbol}]}
        def get(path,params=None):
            if path=="":
                list_calls.append(params)
                if "symbol" in params:return {"items":[row("ok","애플 신제품 공개","NASDAQ:AAPL")]}
                return {"items":[row("bad","아이온큐 지수 편입","NASDAQ:IONQ"),row("wrong","코인베이스 투자의견 하향","NASDAQ:AAPL"),row("market","나스닥 하락 마감","NASDAQ:NVDA")]}
            ident=path[1:];detail_calls.append(ident)
            return {"id":ident,"astDescription":{"type":"root","children":[{"type":"p","children":["원문 내용이다."]}]}}
        r.collect(db,now,stats,get,scope_loader=lambda _:scope)
        self.assertEqual(len(list_calls),2)
        self.assertEqual(len(list_calls[1]["symbol"].split(",")),30)
        self.assertNotIn("market_country",list_calls[0])
        self.assertEqual(list_calls[1]["market_country"],"US")
        self.assertEqual(set(detail_calls),{"ok","market"})
        states=dict(db.execute("SELECT id,status FROM news"))
        self.assertEqual(states,{"ok":"queued","market":"queued","bad":"outside_top30_or_unverified","wrong":"outside_top30_or_unverified"})
        self.assertEqual(json.loads(db.execute("SELECT input FROM news WHERE id='ok'").fetchone()[0])["tickers"],["AAPL"])

    def test_old_stock_not_in_scope_skips_ai_quota_and_export(self):
        from unittest.mock import patch
        now=time.time();db=p.connect_db(":memory:");quota=p.connect_db(":memory:")
        title="아이온큐 지수 편입"
        inp={"headline":title,"body":"기사 본문","tickers":["IONQ","AAPL"]}
        out={"publish":True,"title":title,"keyword":"핵심 이슈","lines":["본문."],"main_category":"시장","category":"지수"}
        db.execute("INSERT INTO news(id,created,title,status,input,result,analyzed_at,source_url) VALUES(?,?,?,?,?,?,?,?)",("old",now,title,"queued",json.dumps(inp),json.dumps(out),now,""))
        db.commit()
        with patch.object(r,"reserve",side_effect=AssertionError("outside top30 must not reserve")):
            r.process(db,quota,"not-used",Counter(),scope={"AAPL":{"symbol":"NASDAQ:AAPL","name":"애플","aliases":["애플"]}})
        self.assertEqual(db.execute("SELECT status FROM news").fetchone()[0],"outside_top30_or_unverified")
        db.execute("UPDATE news SET status='private_ready'")
        self.assertEqual(r.feed(db,now,scope={"AAPL":{"symbol":"NASDAQ:AAPL","name":"애플","aliases":["애플"]}})["items"],[])

    def test_airline_flight_suspension_has_registered_sector_and_theme(self):
        title="미군 공습 이후 항공사들, 쿠바행 항공편 중단"
        headline="미군의 공습 이후 항공사들, 쿠바행 항공편 운항 중단"
        self.assertEqual(r.source_topic(headline),("업종","transport","airline"))
        self.assertEqual(r.classify_reuters({"headline":headline}),("업종","업종"))
        self.assertIsNone(r.source_topic("항공사들의 의견을 청취했다"))
        self.assertIsNone(r.source_topic("항공기 제조업체의 신제품 공개"))
        self.assertEqual(r.classify_reuters({"headline":"뉴욕 증시 하락, 항공사들 쿠바행 항공편 중단"}),("시장","지수"))
        now=max(time.time(),r.RESUME_AFTER+1);db=p.connect_db(":memory:")
        inp={"headline":headline,"body":"항공사들이 쿠바행 항공편을 중단했다.","tickers":[]}
        out={"publish":True,"title":title,"keyword":"쿠바 항공편 중단",
             "lines":["항공사들이 쿠바행 항공편을 중단했다."],"markets":[]}
        db.execute("INSERT INTO news(id,created,title,status,input,result,analyzed_at,source_url) VALUES(?,?,?,?,?,?,?,?)",
                   ("airline",now,title,"private_ready",json.dumps(inp),json.dumps(out),now,"https://kr.tradingview.com/news/reuters.com,2026:test:0/"))
        row=r.feed(db,now)["items"][0]
        self.assertEqual(row["main_category"],"업종")
        self.assertEqual(row["category"],"업종")
        self.assertEqual(row["related_sector_ids"],[next(x["id"] for x in p.taxonomy_prompt()[0]["sectors"] if x["label"]=="산업재")])
        self.assertEqual(row["related_sectors"],["산업재"])
        self.assertEqual(row["related_theme_ids"],[next(x["id"] for x in p.taxonomy_prompt()[0]["themes"] if x["label"]=="에어라인즈")])
        self.assertEqual(row["related_themes"],["에어라인즈"])
        self.assertEqual(row["tickers"],[])
        self.assertEqual(row["markets"],[])
        self.assertEqual(row["keyword"],"항공사 쿠바행 항공편 중단")
        self.assertEqual(row["issues"],[row["keyword"]])
        self.assertEqual(row["title"],title)
        self.assertEqual(row["body"],out["lines"][0])
        self.assertEqual(row["id"],p.digest("reuters:airline")[:16])
        self.assertEqual(r.feed(db,now)["items"][0],row)
        self.assertEqual(json.loads(db.execute("SELECT result FROM news").fetchone()[0]),out)

    def test_explicit_source_sector_and_theme_codes(self):
        for title,pair in [
            ("사이버보안 관련주",("업종","업종")),
            ("사이버 위협 급증, 보안 ETF 급등",("업종","업종")),
            ("양자컴퓨터 관련주 강세",("테마","테마")),
            ("HBM 관련주 상승",("테마","테마")),
            ("월가 하락, 양자컴퓨터 관련주 약세",("시장","지수")),
            ("스페이스X, 루나링크 달 통신망 구축 위해 미국 승인 신청",("종목","제품")),
            ("중동 제련소 가동 재개에 알루미늄 18개월 만의 최저치로 하락",("시장","원자재")),
        ]:
            with self.subTest(title=title):self.assertEqual(r.classify_reuters({"headline":title}),pair)
        self.assertEqual(r.source_topic("양자컴퓨터 관련주 강세"),("테마","software","quantum"))
        self.assertEqual(r.source_topic("사이버보안 관련주"),("업종","security",None))
        self.assertIsNone(r.source_topic("양자컴퓨터를 언급했다"))

    def test_held_source_rows_requeued_without_another_detail_or_ai_call(self):
        db=p.connect_db(":memory:");now=time.time();stats=Counter()
        for ident,title in [("sector","사이버보안 관련주"),("stock","모더나, 특허 소송 배상"),("unknown","뉴욕 공항 승객 대피")]:
            db.execute("INSERT INTO news(id,title,created,status,input) VALUES(?,?,?,?,?)",(ident,title,now,"needs_classification",json.dumps({"headline":title,"body":"실제 원문 본문","provider_tickers":["MRNA","AAPL"]})))
        db.commit()
        r.requeue_source_classification(db,now,{"AAPL":{"symbol":"NASDAQ:AAPL","name":"애플","aliases":["애플"]}},stats)
        self.assertEqual(dict(db.execute("SELECT id,status FROM news")),{"sector":"queued","stock":"outside_top30_or_unverified","unknown":"needs_classification"})
        self.assertEqual(stats,{"review_queued":1,"review_outside_top30_or_unverified":1})

    def test_jnj_source_alias_and_exact_same_event(self):
        scope={"JNJ":{"symbol":"NYSE:JNJ","name":"존슨앤드존슨","aliases":r._NAME_ALIASES["JNJ"]}}
        self.assertEqual(r.verified_stock_symbols("J&J, 55억 달러 규모 탈크 합의 추진",["JNJ"],scope),["JNJ"])
        self.assertEqual(r.classify_reuters({"headline":"J&J, 55억 달러 규모 활석 합의 추진"}),("종목","법률"))
        self.assertTrue(r.same_event("J&J, 55억 달러 규모 탈크 합의 추진",["JNJ"],"J&J, 55억 달러 규모 활석 합의 추진",["JNJ"]))

    def test_actual_weekend_market_articles_recover_without_ticker(self):
        now=max(time.time(),r.RESUME_AFTER+1);db=p.connect_db(":memory:");stats=Counter()
        samples=[
            ("iran","미국·이스라엘, 10개월째 전쟁 대폭 격화 속 이란 공습","미국과 이스라엘이 이란에 군사 공격을 재개했다고 보도했다.",("시장","국제")),
            ("gov",'정부 "이란 공습 영향 24시간 점검..시장 불안 시 필요한 조치 신속 시행"',"정부는 시장 불안에 대응한다고 밝혔다.",("시장","정책")),
            ("chip","미국, 엔비디아 스캔들 이후 중국의 AI 칩 접근 제한 강화","미국의 반도체 수출 제한이다.",("시장","정책")),
            ("g20","G20 정상회의 공동성명 발표","주요국 정상들이 국제경제 현안을 논의했다.",("시장","국제")),
            ("oil","리비아 원유 판매로 2026년 약 300억 달러 수익 발생","리비아 국영석유공사가 원유 판매 결과를 밝혔다.",("시장","원자재")),
        ]
        for ident,title,body,pair in samples:
            inp={"headline":title,"body":body,"tickers":[]}
            self.assertEqual(r.classify_reuters(inp),pair,title)
            self.assertEqual(r.reuters_queue_status(inp,{}),"queued",title)
            self.assertEqual(r.reuters_queue_status({**inp,"body":""},{}),"no_body",title)
            db.execute("INSERT INTO news(id,title,created,status,input) VALUES(?,?,?,?,?)",(ident,title,now,"needs_classification",json.dumps(inp)))
        db.commit();r.requeue_source_classification(db,now,{},stats)
        self.assertEqual(stats["review_queued"],len(samples))
        for ident,title,body,pair in samples:
            x={"publish":True,"title":title,"keyword":"핵심 사건","lines":[body]}
            self.assertEqual(r.classify_generated(x,{"headline":title,"body":body}),"private_ready")
            self.assertEqual((x["main_category"],x["category"]),pair)
        for title in ["제트블루 항공기, 앞바퀴 접힌 채 플로리다에 착륙","미국 야구팀, 홈경기 승리","신제품 가격 전쟁 시작","뉴욕 공항 승객 대피"]:
            self.assertIsNone(r.classify_reuters({"headline":title,"body":"관련 없는 일반 기사 내용."}),title)

    def test_verified_market_article_not_vetoed_by_model_and_retry_once(self):
        headline="미국·이스라엘, 10개월째 전쟁 대폭 격화 속 이란 공습"
        inp={"headline":headline,"body":"미국과 이스라엘이 이란에 대한 군사행동을 재개했다.","tickers":[]}
        x={"publish":False,"title":"미국·이스라엘 이란 공격 재개","keyword":"이란 공격 재개","lines":["미국과 이스라엘이 이란에 대한 군사행동을 재개했다."]}
        self.assertEqual(r.classify_generated(x,inp),"private_ready")
        self.assertEqual((x["main_category"],x["category"]),("시장","국제"))
        self.assertTrue(x["publish"])
        self.assertEqual(r.classify_generated({"publish":False,"lines":[]},inp),"needs_editorial_review")
        now=time.time();db=p.connect_db(":memory:")
        for ident,title,body,age in [("market",headline,inp["body"],60),("old",headline,inp["body"],21601),("empty",headline,"",60),("unknown","무관한 기사","일반 내용",60)]:
            db.execute("INSERT INTO news(id,title,created,status,input) VALUES(?,?,?,?,?)",(ident,title,now-age,"rejected",json.dumps({"headline":title,"body":body,"tickers":[]})))
        db.commit();stats=Counter();r.requeue_verified_market_rejections(db,now,{},stats)
        self.assertEqual(stats["market_relevance_requeued"],1)
        self.assertEqual(db.execute("SELECT status FROM news WHERE id='market'").fetchone()[0],"queued")
        db.execute("UPDATE news SET status='rejected' WHERE id='market'");db.commit()
        r.requeue_verified_market_rejections(db,now,{},stats)
        self.assertEqual(stats["market_relevance_requeued"],1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM news WHERE status='queued'").fetchone()[0],0)

    def test_complete_verified_market_summary_with_no_keyword_recovers_without_model(self):
        now=max(time.time(),r.RESUME_AFTER+1);db=p.connect_db(":memory:");stats=Counter()
        headline="미국·이스라엘 이란 공습 재개"
        inp={"headline":headline,"body":"검증된 원문 내용.","tickers":[]}
        out={"id":1,"title":"미국·이스라엘 이란 공습 재개","lines":["원문에 근거한 기사 요약."],"publish":True}
        for ident,body,lines in [("complete",inp["body"],out["lines"]),("empty_source","",out["lines"]),("empty_output",inp["body"],[])]:
            db.execute("INSERT INTO news(id,title,created,status,input,result,analyzed_at,source_url) VALUES(?,?,?,?,?,?,?,?)",(ident,headline,now,"needs_editorial_review",json.dumps({**inp,"body":body}),json.dumps({**out,"lines":lines}),now,"https://kr.tradingview.com/news/example/"+ident))
        db.commit();r.recover_complete_market_articles(db,now,{},stats)
        self.assertEqual(stats["market_complete_recovered"],1)
        items=r.feed(db,now)["items"];self.assertEqual(len(items),1)
        self.assertEqual(items[0]["keyword"],"");self.assertEqual(items[0]["issues"],[])
        self.assertEqual(items[0]["title"],out["title"])
        self.assertEqual(items[0]["body"],out["lines"][0])
        self.assertFalse(r.valid({**out,"main_category":"종목","category":"제품"}))

    def test_simple_keyword_prompt_and_fallback_only_fill_missing_metadata(self):
        from unittest.mock import patch
        from io import BytesIO
        self.assertTrue(r.PROMPT.endswith("키워드는 기사의 핵심 사건을 3~6어절 내외의 자연스러운 한국어 문구 하나로 작성한다."))
        self.assertNotIn("부수 수치",r.PROMPT)
        now=max(time.time(),r.RESUME_AFTER+1);db=p.connect_db(":memory:");quota=p.connect_db(":memory:")
        title="미국·이스라엘 이란 공습 재개"
        inp={"headline":title,"body":"실제 원문 내용.","tickers":[]}
        out={"id":1,"title":title,"lines":["검증된 시장 기사 본문."],"publish":True,"main_category":"시장","category":"국제","keyword":""}
        db.execute("INSERT INTO news(id,title,created,status,input,result,analyzed_at,source_url) VALUES(?,?,?,?,?,?,?,?)",("market",title,now,"private_ready",json.dumps(inp),json.dumps(out),now,"https://kr.tradingview.com/news/example/market"));db.commit()
        reply={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"keyword":"이란 공습 재개"})}}],"usage":{"total_tokens":100}}
        def fake(req,timeout):
            payload=json.loads(req.data)
            self.assertEqual(payload["messages"][0]["content"],r.KEYWORD_PROMPT)
            return BytesIO(json.dumps(reply).encode())
        with patch.object(r.urllib.request,"urlopen",side_effect=fake) as call:
            self.assertTrue(r.fill_missing_market_keyword(db,quota,"test",now,{}))
            self.assertFalse(r.fill_missing_market_keyword(db,quota,"test",now+61,{}))
            self.assertEqual(call.call_count,1)
        result=json.loads(db.execute("SELECT result FROM news WHERE id='market'").fetchone()[0])
        self.assertEqual(result,{**out,"keyword":"이란 공습 재개"})
        self.assertEqual(r.feed(db,now)["items"][0]["keyword"],"이란 공습 재개")

    def test_market_links_from_actual_source_without_new_editor_call(self):
        self.assertEqual(r.source_market_links({"headline":"국제 정세","body":"WTI 선물 가격이 상승했다."},{"main_category":"시장","markets":[]}),["WTI 유가"])
        self.assertEqual(r.source_market_links({"headline":"정부 시장 대응","body":"국제유가 변동 가능성을 점검한다."},{"main_category":"시장","markets":["WTI 유가"]}),["WTI 유가"])
        self.assertEqual(r.source_market_links({"headline":"기업 실적","body":"매출 300억 달러."},{"main_category":"시장","markets":[]}),[])
        self.assertEqual(r.source_market_links({"headline":"개별 기업","body":"WTI 가격이 올랐다."},{"main_category":"종목","markets":[]}),[])
        now=max(time.time(),r.RESUME_AFTER+1);db=p.connect_db(":memory:")
        inp={"headline":"이란·미국 국제 갈등으로 공습 발생","body":"WTI 선물 가격이 상승했다.","tickers":[]}
        out={"publish":True,"title":"국제 갈등 관련 시장 뉴스","lines":["원문에 근거한 유가 상승 사실."],"keyword":"국제 갈등 유가 상승"}
        db.execute("INSERT INTO news(id,title,created,status,input,result,analyzed_at,source_url) VALUES(?,?,?,?,?,?,?,?)",("market",inp["headline"],now,"private_ready",json.dumps(inp),json.dumps(out),now,"https://kr.tradingview.com/news/example/market"))
        db.commit()
        self.assertEqual(r.feed(db,now)["items"][0]["markets"],["WTI 유가"])
