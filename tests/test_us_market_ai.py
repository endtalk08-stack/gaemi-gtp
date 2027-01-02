import datetime as dt
import unittest

from backend import us_market_ai as m

NOW = dt.datetime(2026, 12, 4, 6, 0, tzinfo=dt.timezone.utc)


def naver(title, hours_ago, url):
    from email.utils import format_datetime
    return {"title": title, "description": "요약", "link": url, "originallink": url,
            "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}


def stored(rows):
    return [{"title": r["title"], "url": r["originallink"], "description": r["description"],
             "published_at": r["pubDate"]} for r in rows]


class MarketAiTests(unittest.TestCase):
    def test_validate(self):
        good = {"keywords": ["반도체주 강세로 상승"],
                "lines": ["올랐다.", "강세를 보였다."], "source_ids": [1]}
        self.assertEqual(m.validate(good, 2), [])
        self.assertEqual(m.validate({**good, "keywords": []}, 2), [])   # no reason found: allowed
        self.assertIn("keywords", m.validate({**good, "keywords": ["반도체주 반등", "유가 급락"]}, 2))
        self.assertIn("lines", m.validate({**good, "lines": ["a다.", "b다.", "c다."]}, 2))
        self.assertIn("source_ids", m.validate({**good, "source_ids": [5]}, 2))

    def test_no_reason_is_not_published_and_never_asked_again(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        news = lambda: [naver("국제 금값 하락 달러 강세", 1, "https://a/1")]
        calls = []
        def groq(msg):
            calls.append(msg)
            return {"keywords": [], "lines": [], "source_ids": []}, 100
        out = m.analyze("gold", now=NOW, quotes=quotes, groq=groq, fetch=lambda a: stored(news()), reader=lambda *a, **k: [])
        self.assertEqual(out["status"], "no_reason")
        bad = m.analyze("gold", now=NOW, quotes=quotes,
                        groq=lambda msg: (calls.append(msg) or {"keywords": ["달러 강세"], "lines": ["x다."], "source_ids": []}, 10),
                        fetch=lambda a: stored(news()), reader=lambda *a, **k: [])
        self.assertEqual(bad["status"], "invalid")
        self.assertEqual(len(calls), 2)   # one request each, no retry

    def test_banmal_is_asked_once_more_then_dropped(self):
        quotes = {"sp500": {"price": 7297, "change_pct": -1.47, "change": -108}}
        found = lambda a: stored([naver("뉴욕증시 하락 마감 AI 수익성 우려", 1, "https://a/1")])
        banmal = {"keywords": ["AI 수익성 우려"], "lines": ["내렸어요.", "하락했어요."], "source_ids": [1]}
        good = {"keywords": ["AI 수익성 우려"], "lines": ["내렸다.", "하락했다."], "source_ids": [1]}
        calls = []
        def twice(answers):
            def groq(msg):
                calls.append(msg)
                return answers[len(calls) - 1 if len(calls) <= len(answers) else -1], 10
            return groq
        ok = m.analyze("sp500", now=NOW, quotes=quotes, groq=twice([banmal, good]), fetch=found, reader=lambda *a, **k: [])
        self.assertEqual((ok["status"], len(calls)), ("ok", 2))
        calls.clear()
        dropped = m.analyze("sp500", now=NOW, quotes=quotes, groq=twice([banmal, banmal]), fetch=found, reader=lambda *a, **k: [])
        self.assertEqual((dropped["status"], len(calls)), ("bad_tone", 2))
        self.assertTrue(m.polite(good) and not m.polite(banmal))

    def test_no_publish_run_when_us_market_is_closed(self):
        from backend.us_news_shared import us_trading_day
        sat = dt.datetime(2026, 12, 5, 16, 10, tzinfo=dt.timezone.utc)   # KST Sun 01:10 = New York Saturday
        fri_close = dt.datetime(2026, 12, 4, 22, 10, tzinfo=dt.timezone.utc)   # KST Sat 07:10 = New York Friday
        self.assertIsNone(us_trading_day(sat))
        self.assertIsNotNone(us_trading_day(fri_close))

    def test_message_is_like_the_stock_message(self):
        quotes = {"sox": {"price": 10000, "change_pct": 3.9, "change": 375}}
        msg = m.build_user_message("sox", quotes, [{"title": "반도체 강세", "_published": NOW, "source": "네이버", "body": "본문"}])
        self.assertEqual(msg, "대상: 필라델피아 반도체 (SOX)\n오늘 움직임: 상승\n실제 시세(기준): 현재가/수준 10000포인트, 전일 대비 등락률 3.9%, 변동 폭 375포인트\n시세 기준 시각: 미확인 (기사 발행 시각과 구분)\n\n기사:\n[1] (네이버, 12-04 15:00) 반도체 강세 / 본문")
        self.assertEqual(set(m.DEFAULT_ASSETS), {asset for asset, config in m.ASSETS.items() if config.get("market", "US") == "US"})

    def test_analyze_ok_keeps_keywords_and_no_news(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        answer = {"keywords": ["달러 강세와 실질금리 상승으로 하락"], "lines": ["a했다.", "b했다."], "source_ids": [1]}
        out = m.analyze("gold", now=NOW, quotes=quotes, groq=lambda msg: (answer, 100),
                        fetch=lambda a: stored([naver("국제 금값 하락 달러 강세 부담 실질금리 상승", 1, "https://a/1")]), reader=lambda *a, **k: [])
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["keywords"], ["달러 강세와 실질금리 상승으로 하락"])
        self.assertNotIn("title", out)
        none = m.analyze("gold", now=NOW, quotes=quotes, groq=None, fetch=lambda a: stored([]),
                         reader=lambda *a, **k: [])
        self.assertEqual(none["status"], "no_news")

    def test_bodies_are_read_without_link_text(self):
        seen = {}
        def reader(items, **kw):
            seen.update(kw)
            return [{"text": "가" * 400}]
        rows, _ = m.collect_naver("gold", NOW, fetch=lambda a: stored([naver("국제 금값 하락", 1, "https://a/1")]), reader=reader)
        self.assertTrue(seen.get("skip_links"))
        self.assertEqual(rows[0]["body"], "가" * 400)

    def test_tv_quote_uses_previous_close(self):
        data = {"data": {"data": {"lp": 5.072, "prev_close_price": 5.093, "ch": -0.021, "chp": -0.41}}}
        q = m.tv_quote("TVC:US10Y", get=lambda path: data)
        self.assertEqual((q["change"], q["change_pct"]), (-0.021, -0.41))

    def test_publish_uploads_ok_items_with_sources(self):
        answer = {"keywords": ["달러 강세로 하락"], "lines": ["금이 달러 강세로 하락했다.", "부담이 됐다."], "source_ids": [1]}
        uploaded = {}
        orig = (m.fetch_quotes, m.analyze)
        m.fetch_quotes = lambda ids: {"gold": {"price": 1, "change_pct": -1.5, "change": -50}}
        real = orig[1]
        m.analyze = lambda a, **k: real(a, groq=lambda msg: (answer, 10),
                                        fetch=lambda a: stored([naver("국제 금값 하락 달러 강세", 1, "https://a/1")]),
                                        reader=lambda *x, **kw: [], **k)
        try:
            import tempfile, os
            with tempfile.TemporaryDirectory() as d:
                m.run(["gold"], now=NOW, output=os.path.join(d, "o.json"), publish=True,
                      upload=lambda payload, key: uploaded.update({key: payload}))
        finally:
            m.fetch_quotes, m.analyze = orig
        item = uploaded["news/ai/us/MARKET.json"]["items"][0]
        self.assertEqual((item["asset"], item["keywords"], item["change_pct"]), ("gold", ["달러 강세로 하락"], -1.5))
        self.assertEqual(item["sources"][0]["url"], "https://a/1")

    def test_publish_uploads_after_each_finished_asset(self):
        answer = {"keywords": ["금리 인상 우려"], "lines": ["a다.", "b다."], "source_ids": [1]}
        counts, stamps = [], []
        ticks = iter(NOW + dt.timedelta(minutes=3 * n) for n in range(1, 5))
        orig = (m.fetch_quotes, m.analyze)
        m.fetch_quotes = lambda ids: {"gold": {"price": 1, "change_pct": -1.5, "change": -50},
                                      "wti": {"price": 1, "change_pct": 1.0, "change": 1}}
        real = orig[1]
        m.analyze = lambda a, **k: real(a, groq=lambda msg: (answer, 10),
                                        fetch=lambda a: stored([naver("국제 금값 하락 유가 하락 금리 인상 우려", 1, "https://a/1")]),
                                        reader=lambda *x, **kw: [], **k)
        try:
            import tempfile, os
            with tempfile.TemporaryDirectory() as d:
                m.run(["gold", "wti"], now=NOW, output=os.path.join(d, "o.json"), publish=True,
                      sleeper=lambda s: None, clock=lambda: next(ticks),
                      upload=lambda payload, key: (counts.append(len(payload["items"])),
                                                   stamps.append([i["generated_at"] for i in payload["items"]])))
        finally:
            m.fetch_quotes, m.analyze = orig
        self.assertEqual(counts, [1, 2])
        self.assertEqual(len(set(stamps[-1])), 2)   # each item has its own finish time

    def test_publish_skips_dow_sp500_sox_and_korean_fx_but_preserves_all_other_assets(self):
        from unittest.mock import patch
        expected = ["nasdaq", "btc", "us10y", "dxy", "gold", "wti"]
        uploads = []
        def fake_analyze(asset, **kwargs):
            return {"asset": asset, "name": m.ASSETS[asset]["name"], "status": "ok",
                    "keywords": ["원인으로 상승"], "lines": ["원인으로 상승했다."], "source_ids": []}
        with patch.object(m, "fetch_quotes", return_value={}) as quotes, patch.object(m, "analyze", side_effect=fake_analyze) as analyze:
            result = m.run(m.DEFAULT_ASSETS, now=NOW, publish=True, sleeper=lambda _: None,
                           upload=lambda payload, key: uploads.append(payload))
        quotes.assert_called_once_with(expected)
        self.assertEqual([c.args[0] for c in analyze.call_args_list], expected)
        self.assertEqual([x["asset"] for x in result["results"]], expected)
        self.assertEqual([x["asset"] for x in uploads[-1]["items"]], expected)
        self.assertIn("sp500", m.DEFAULT_ASSETS)
        self.assertIn("dow", m.DEFAULT_ASSETS)
        self.assertIn("sox", m.DEFAULT_ASSETS)  # original source collection remains
        self.assertIn("usdkrw", m.DEFAULT_ASSETS)  # 16:00 FX article collection remains

    def test_collect_keeps_24_hours_in_r2(self):
        uploaded = {}
        old = {"title": "국제 금값 상승", "url": "https://old/1", "published_at": (NOW - dt.timedelta(hours=30)).isoformat(),
               "collected_at": (NOW - dt.timedelta(hours=30)).isoformat()}
        kept = m.collect_asset("gold", now=NOW, search=lambda q, **k: [naver("국제 금값 하락", 1, "https://a/1")],
                               read_stored=lambda a: [old], upload=lambda payload, key: uploaded.update({key: payload}))
        self.assertEqual(kept, 1)
        self.assertEqual([i["url"] for i in uploaded["news/stocks/us/MKT-GOLD.json"]["items"]], ["https://a/1"])

    def test_collect_is_an_error_when_every_naver_search_fails(self):
        def failing(q, **k):
            raise RuntimeError("naver_down")
        with self.assertRaisesRegex(RuntimeError, "all_naver_news_queries_failed"):
            m.collect_asset("gold", now=NOW, search=failing, read_stored=lambda a: [], upload=lambda p, k: None)

    def test_one_failed_search_is_not_an_error_when_others_work(self):
        calls = []
        def partly(q, **k):
            calls.append(q)
            if len(calls) == 1:
                raise RuntimeError("naver_down")
            return [naver("국제 금값 하락", 1, "https://a/1")]
        kept = m.collect_asset("gold", now=NOW, search=partly, read_stored=lambda a: [], upload=lambda p, k: None)
        self.assertEqual(kept, 1)

    def test_prompt_is_the_owner_prompt_in_polite_form_with_news_style_output(self):
        self.assertIn("한국어 뉴스 기사체로 답변하세요", m.SYSTEM_PROMPT)
        self.assertIn("각 1문장, 뉴스 기사체로 쓰세요.", m.SYSTEM_PROMPT)
        self.assertIn("lines[0]을 반복하지 말고", m.SYSTEM_PROMPT)
        self.assertIn("완성된 문구 하나만 작성하세요.", m.SYSTEM_PROMPT)
        self.assertNotIn("짧게", m.SYSTEM_PROMPT)
        self.assertIn("두 개 이상이면 본문에 나온 직접 원인을 모두 한 문구에 포함하세요.", m.SYSTEM_PROMPT)
        self.assertNotIn("해요체", m.SYSTEM_PROMPT)
        self.assertNotIn("근거가 약할 때", m.SYSTEM_PROMPT)
        self.assertIn("이유를 찾지 못하면 keywords, lines, source_ids를 모두 빈 목록으로 쓰세요", m.SYSTEM_PROMPT)

    def test_market_free_prompt_removes_the_entire_two_sentence_structure(self):
        self.assertIn("문장 수 제한 없이", m.US_FREE_PROMPT)
        self.assertIn("구체적인 사실, 배경과 시장 영향", m.US_FREE_PROMPT)
        for obsolete in ("정확히 2개", "원인은 한 단계만", "lines[0]", "lines[1]", "한 가지만"):
            self.assertNotIn(obsolete, m.US_FREE_PROMPT)
        self.assertEqual(m.US_CLOSE_PROMPT, m.US_FREE_PROMPT)
        self.assertEqual(m.US_FREE_PROMPT.replace(m._FREE_MARKET_RULE, m._TWO_LINE_RULE), m.SYSTEM_PROMPT)
        lines=["나스닥은 금리 상승으로 하락했다.", "시장에서 확인된 구체적 배경이 있었다.",
               "관련 업종에서 별도의 움직임이 확인됐다.", "기사에서 확인한 영향도 있었다."]
        answer={"keywords":["금리 상승으로 하락"],"lines":lines,"source_ids":[1]}
        self.assertEqual(m.validate(answer,3,free_lines=True),[])
        result={"asset":"nasdaq","name":"나스닥","quote":{},"keywords":answer["keywords"],
                "lines":lines,"source_ids":[1],"headlines":[{"title":"기사","url":"https://example.com/article","published_at":NOW.isoformat()}]}
        self.assertEqual(m.site_item(result,NOW.isoformat())["lines"],lines)

    def test_title_must_name_the_asset(self):
        self.assertTrue(m.title_ok("gold", "[금시세]금값 5일 가격은?"))
        self.assertFalse(m.title_ok("gold", "서브컬처 축제 AGF 개막"))
        self.assertFalse(m.title_ok("usdkrw", "[서학개미 레이더] 코스피 5% 급락 여진…비트코인 4만 4,000달러대로"))
        self.assertTrue(m.title_ok("usdkrw", "원·달러 환율 1,322원 마감"))

    def test_market_filter_is_not_the_stock_filter(self):
        cases = [("nasdaq", "美 증시 '하루 23시간' 열리는데…월가가 마냥 웃지 못하는 이유", False),
                 ("nasdaq", "뉴욕 증시 일제히 하락...트럼프 연준 금리 인하해야", True),
                 ("wti", "주유소 기름값 29주째 하락… 국제유가 상승에 반등 우려", False),
                 ("wti", "국제유가 이틀 연속 하락…고용지표 부진에 수요 우려", True),
                 ("usdkrw", "10만 엔 환전 82만 원대 시대 열렸다...원·엔 환율 장중 816원대 추락", False),
                 ("usdkrw", "원·달러 환율, 장중 1314원대까지 하락", True),
                 ("gold", "비트코인 14% 털릴 때 금은 올랐다…디지털 금?", False),
                 ("us10y", "[뉴욕채권] 고용이 연출한 강세 드라마…10년물 잠시 5% 아래로", True)]
        for asset, title, expected in cases:
            self.assertEqual(m.title_ok(asset, title), expected, (asset, title))

    def test_collect_drops_articles_without_the_asset_in_the_title(self):
        uploaded = {}
        old = {"title": "한화오션 6%대 하락", "url": "https://old/1", "published_at": (NOW - dt.timedelta(hours=2)).isoformat(),
               "collected_at": (NOW - dt.timedelta(hours=2)).isoformat()}
        kept = m.collect_asset("gold", now=NOW, search=lambda q, **k: [naver("국제 금값 하락", 1, "https://a/1"), naver("삼천당제약 하락", 1, "https://a/2")],
                               read_stored=lambda a: [old], upload=lambda p, k: uploaded.update({k: p}))
        self.assertEqual(kept, 1)
        self.assertEqual([i["url"] for i in uploaded["news/stocks/us/MKT-GOLD.json"]["items"]], ["https://a/1"])

    def test_keywords_must_be_issue_plus_meaning(self):
        self.assertEqual(m.meaningful_keywords(["물가 부담", "AI", "비트코인", "#고용 견조", "금리"]), ["물가 부담", "고용 견조"])
        self.assertEqual(m.meaningful_keywords(["양자컴퓨터 보안"]), [])
        self.assertEqual(m.meaningful_keywords(["비트코인 급등", "물가 부담", "금리 인상 우려", "실적 기대"]),
                         ["비트코인 급등", "물가 부담", "금리 인상 우려"])

    def test_market_wrap_articles_come_first(self):
        found = [naver("국제유가 하락 소식 %d" % i, 1 + i, "https://n/%d" % i) for i in range(4)] + \
                [naver("[뉴욕유가] 고용 부진에 WTI 81달러대", 20, "https://wrap/1")]
        rows, _ = m.select_naver("wti", stored(found), NOW)
        self.assertEqual(rows[0]["url"], "https://wrap/1")
        self.assertEqual(len(rows), 5)

    def test_newest_ten_stored_articles_only(self):
        found = [naver("금값 기사 %d" % i, 1 + i, "https://n/%d" % i) for i in range(13)]
        rows, _ = m.collect_naver("gold", NOW, fetch=lambda a: stored(found), reader=lambda *a, **k: [])
        self.assertEqual([r["url"] for r in rows], ["https://n/%d" % i for i in range(10)])

    def test_percent_far_bigger_than_todays_move_is_wrong(self):
        quote = {"change": -1.27, "change_pct": -1.51}
        bad = {"keywords": ["WTI 19% 하락"], "lines": ["WTI가 하락했다.", "압박했다."]}
        ok = {"keywords": ["고용 부진"], "lines": ["WTI가 1.5% 하락했다.", "CPI 0.3% 상승 영향이다.", "브렌트유는 19% 하락했다.", "거래량은 일주일 전 대비 30% 줄었다."]}
        self.assertTrue(m.percent_off("wti", quote, bad))
        self.assertFalse(m.percent_off("wti", quote, ok))

    def test_contextual_rate_threshold_not_confused_with_index_return(self):
        original = {"keywords": ["미국 국채금리 상승·반도체주 약세로 하락"],
                    "lines": ["나스닥은 오늘 0.6% 하락하며 마감했다.",
                              "미국 10년물 국채금리가 5%를 넘어 상승하면서 투자심리가 악화됐다.",
                              "반도체주 전반의 약세가 이어졌다.",
                              "나스닥은 이틀 연속 하락했다."], "source_ids": [1, 2, 3]}
        quote = {"change_pct": -0.61, "change": -154.3}
        self.assertFalse(m.percent_off("nasdaq", quote, original))
        for line in [
            "미국 10년물 국채금리가 장중 5.10%까지 상승하며 5% 선을 유지했습니다.",
            "미국 10년물 국채금리가 5% 선을 유지했다.",
            "엔비디아는 9% 떨어졌다.",
            "나스닥 상장 종목은 19% 상승했다.",
            "나스닥100 지수는 19% 하락했다.",
        ]:
            self.assertFalse(m.percent_off("nasdaq", quote, {**original, "lines": [line]}))
        for line in ["나스닥은 오늘 19% 하락했다.", "나스닥 지수는 전 거래일 대비 700포인트(19%) 하락했다."]:
            self.assertTrue(m.percent_off("nasdaq", quote, {**original, "lines": [line]}))
        self.assertFalse(m.percent_off("us10y", {"change": .038, "change_pct": .76},
                                      {**original, "lines": ["미국 10년물 국채금리는 5.10%까지 상승했다.", "미국 10년물 국채금리는 3.8bp 상승했다."]}))
        self.assertTrue(m.percent_off("us10y", {"change": .038, "change_pct": .76},
                                     {**original, "lines": ["미국 10년물 국채금리는 300bp 상승했다."]}))

        # Test the publishing entry point: strip only the index return, keep the contextual treasury rate.
        from unittest.mock import patch
        heads = [{"title": "뉴욕증시 하락 마감", "body": original["lines"][1],
                  "url": "https://example.com/market", "source": "시험", "_published": NOW}]
        with patch.object(m, "collect_naver", return_value=(heads, {})):
            result = m.analyze("nasdaq", now=NOW, quotes={"nasdaq": quote},
                               groq=lambda message: ({**original, "source_ids": [1]}, 10))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(m.site_item(result, NOW.isoformat())["lines"], ["나스닥은 오늘 하락하며 마감했다.", *original["lines"][1:]])

        self.assertIn("한 달", m.SYSTEM_PROMPT)

    def test_primary_quote_confusion_at_publishing_entrypoint(self):
        from unittest.mock import patch
        examples = [
            ("btc", {"price":90000,"change_pct":2.29,"change":2015}, "비트코인은 기관 매수에 1.12% 상승했다.", "비트코인은 기관 매수에 상승했다."),
            ("wti", {"price":61,"change_pct":-1.65,"change":-1.01}, "WTI는 수요 우려로 3.26% 하락했다.", "WTI는 수요 우려로 하락했다."),
            ("usdkrw", {"price":1440,"change_pct":-0.02,"change":-.29}, "환율이 225원대에서 200원대 초반으로 하락했다.", None),
            ("us10y", {"price":4.1,"change_pct":.76,"change":.031}, "안전자산 수요 증가로 국채 금리가 상승했다.", None),
            ("us10y", {"price":4.1,"change_pct":.76,"change":.031}, "미국 10년물 국채금리는 물가 상승 우려로 상승했다.", "미국 10년물 국채금리는 물가 상승 우려로 상승했다.")
        ]
        facts = "원유 재고가 200만 배럴 감소했고 소비자물가는 3.2% 상승했다."
        for asset,quote,line,expected in examples:
            heads=[{"title":"시황 기사","body":line+" "+facts,"url":"https://example.com/article","source":"시험","_published":NOW}]
            answer={"keywords":["시장 변동 요인"],"lines":[line,facts],"source_ids":[1]}
            with self.subTest(asset=asset,line=line), patch.object(m,"collect_naver",return_value=(heads,{})):
                calls=[]
                def groq(message):
                    calls.append(message)
                    return answer,10
                result=m.analyze(asset,now=NOW,quotes={asset:quote},groq=groq)
                self.assertEqual(len(calls),1)
                if expected is None:
                    self.assertEqual(result["status"],"wrong_number")
                else:
                    self.assertEqual(result["status"],"ok")
                    self.assertEqual(result["lines"],[expected,facts])
                    self.assertEqual(m.site_item(result,NOW.isoformat())["change_pct"],quote["change_pct"])
    def test_exact_production_examples_fail_safe_or_preserve_independent_cause(self):
        from unittest.mock import patch
        btc_line="비트코인은 연준 의사록에서 추가 금리 인상 가능성이 제시된 가운데에도 전날보다 1.12% 상승해 4만8,373.35달러에 거래되었습니다."
        wti_line="WTI는 12월 31일 배럴당 76.36달러로 전일 대비 3.26% 급락하며 하락 마감했다."
        yield_line="또한 지정학적 리스크가 확대되면서 투자심리가 위축돼 안전자산 선호가 강화돼 국채수요가 증가, 금리 상승을 부추겼다."
        cases=[
            ("btc",{"price":49000,"change_pct":2.29,"change":1100},btc_line,
             "기관 투자자의 매수 수요가 비트코인 상승을 뒷받침했다.", "기관 매수 수요로 상승",
             ["비트코인은 연준 의사록에서 추가 금리 인상 가능성이 제시된 가운데에도 전날보다 상승했다.","기관 투자자의 매수 수요가 비트코인 상승을 뒷받침했다."]),
            ("wti",{"price":77,"change_pct":-1.65,"change":-1.2},wti_line,
             "원유 재고가 200만 배럴 증가하고 수요 둔화 우려가 가격을 압박했다.", "재고 증가·수요 우려로 하락",
             ["원유 재고가 200만 배럴 증가하고 수요 둔화 우려가 가격을 압박했다."]),
            ("us10y",{"price":4.1,"change_pct":.76,"change":.031},yield_line,
             "미국 10년물 국채금리는 상승했다.", "안전자산 선호 확대로 상승",None),
        ]
        for asset,quote,line,cause,keyword,expected in cases:
            heads=[{"title":"당일 시장 시황","body":line+" "+cause,"url":"https://example.com/today","source":"시험","_published":NOW}]
            answer={"keywords":[keyword],"lines":[line,cause],"source_ids":[1]}
            with self.subTest(asset=asset),patch.object(m,"collect_naver",return_value=(heads,{})):
                calls=[]
                def groq(message):
                    calls.append(message)
                    return answer,10
                result=m.analyze(asset,now=NOW,quotes={asset:quote},groq=groq)
                self.assertEqual(len(calls),1)
                if expected is None:
                    self.assertEqual(result["status"],"wrong_number")
                else:
                    self.assertEqual(result["status"],"ok")
                    self.assertEqual(result["lines"],expected)
                    self.assertEqual(m.site_item(result,NOW.isoformat())["change_pct"],quote["change_pct"])
        # A standalone quote is never sufficient reason to publish.
        self.assertIsNone(m.sanitize_primary_figures("wti",{"keywords":["수요 둔화로 하락"],"lines":[wti_line]},cases[1][1]))

    def test_wti_production_self_cause_is_removed_without_losing_evidence(self):
        from unittest.mock import patch
        quote={"price":80.87,"change_pct":4.15,"change":3.21}
        answer={"keywords":["미국과 이란 긴장 고조·국제유가 급등으로 상승"],
                "lines":["WTI 선물은 오늘 상승한 80.87달러 수준을 기록하며 급등세를 이어갔다.",
                         "미국과 이란 간 지정학적 긴장이 재점화되면서 국제유가가 큰 폭으로 상승했으며, 이는 WTI 가격 상승의 직접적인 원인으로 작용했다.",
                         "특히 뉴욕증시가 금리 인상 우려와 위험자산 위축에도 불구하고 원유 공급 차질 우려에 따라 원유 가격이 급등하면서 WTI가 상승세를 보였다."],
                "source_ids":[1]}
        head={"title":"뉴욕증시 하락 마감...유가 급등·금리 인상 우려","body":" ".join(answer["lines"]),
              "url":"https://example.com/today","source":"시험","_published":NOW}
        with patch.object(m,"collect_naver",return_value=([head],{})):
            calls=[]
            def groq(message):
                calls.append(message)
                return answer,10
            result=m.analyze("wti",now=NOW,quotes={"wti":quote},groq=groq)
        self.assertEqual(len(calls),1)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["keywords"],["미국과 이란 긴장 고조 영향으로 상승"])
        self.assertEqual(result["lines"],["미국과 이란 간 지정학적 긴장이 재점화되면서 국제유가가 큰 폭으로 상승했다.",answer["lines"][2]])
        self.assertEqual(m.site_item(result,NOW.isoformat())["change_pct"],4.15)
        self.assertIsNone(m.repair_wti_redundancy({"keywords":["국제유가 급등으로 상승"],"lines":[answer["lines"][0]]}))
        normal={"keywords":["원유 재고 증가로 하락"],"lines":["원유 재고가 200만 배럴 늘면서 가격이 하락했다."],"source_ids":[1]}
        self.assertEqual(m.repair_wti_redundancy(normal),normal)

    def test_long_horizon_only_sources_are_not_current_market_reasons(self):
        from unittest.mock import patch
        quote={"price":1440,"change_pct":-0.02,"change":-.29}
        heads=[{"title":"외국인 주식자금 690억달러 빠졌는데…환율은 225원 뚝","body":"올해 하반기 누적 외국인 자금 유출에도 불구하고 환율이 225원 하락한 것으로 집계됐다.","url":"https://example.com/historical","source":"시험","_published":NOW}]
        answer={"keywords":["외국인 자금 유출로 하락"],"lines":["환율은 외국인 자금 유출에 하락했다."],"source_ids":[1]}
        with patch.object(m,"collect_naver",return_value=(heads,{})):
            result=m.analyze("usdkrw",now=NOW,quotes={"usdkrw":quote},groq=lambda _: (answer,10))
        self.assertEqual(result["status"],"no_reason")
        current={"title":"원·달러 환율, 전장보다 하락","body":"달러 약세로 이날 원·달러 환율이 소폭 하락했다. 소비자물가는 3.2% 상승했다.","url":"https://example.com/today","source":"시험","_published":NOW}
        good={"keywords":["달러 약세로 하락"],"lines":["환율은 달러 약세로 하락했다.","소비자물가는 3.2% 상승했다."],"source_ids":[1,2]}
        with patch.object(m,"collect_naver",return_value=(heads+[current],{})):
            result=m.analyze("usdkrw",now=NOW,quotes={"usdkrw":quote},groq=lambda _: (good,10))
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["lines"],good["lines"])

    def test_quote_reference_time_and_context_are_preserved(self):
        quote={"price":10000,"change_pct":3.9,"change":375,"at":NOW.timestamp()}
        msg=m.build_user_message("sox",{"sox":quote},[{"title":"기사","body":"본문","source":"시험","_published":NOW-dt.timedelta(hours=1)}])
        self.assertIn("시세 기준 시각: 2026-12-04 15:00 KST",msg)
        self.assertIn("12-04 14:00",msg)
        self.assertIn("현재가/수준 10000포인트, 전일 대비 등락률 3.9%, 변동 폭 375포인트",msg)
        rate=m.quote_context("us10y",{"price":4.1,"change_pct":0.76,"change":0.031})
        self.assertIn("현재가/수준 4.1%, 전일 대비 등락률 0.76%, 변동 폭 0.031%p",rate)
        self.assertIn("현재가/수준 1440원",m.quote_context("usdkrw",{"price":1440,"change_pct":-0.02,"change":-0.29}))

    def test_keeps_the_single_ai_keyword_with_both_causes_verbatim(self):
        from unittest.mock import patch
        quotes = {"nasdaq": {"price": 21000, "change_pct": -3.03, "change": -640}}
        heads = [{"title": "뉴욕증시 하락 마감", "body": "AI 자금난과 금리 인상 우려로 나스닥 지수가 하락했다.",
                  "url": "https://example.com/market", "source": "시험", "_published": NOW}]
        answer = {"keywords": ["AI 자금난·금리 인상 우려로 하락"],
                  "lines": ["나스닥은 AI 자금난과 금리 인상 우려로 하락했다.",
                            "기술주에 매도세가 몰렸다."], "source_ids": [1]}
        with patch.object(m, "collect_naver", return_value=(heads, {})):
            result = m.analyze("nasdaq", now=NOW, quotes=quotes, groq=lambda message: (answer, 10))
        item = m.site_item(result, NOW.isoformat())
        self.assertEqual(item["keywords"], ["AI 자금난·금리 인상 우려로 하락"])
        self.assertEqual(item["headline"], item["keywords"][0])
        self.assertEqual(item["lines"], answer["lines"])
        self.assertEqual(item["keywords"], answer["keywords"])

    def test_keywords_must_be_in_the_cited_titles(self):
        heads = [{"title": "미 달러화 하락…엔비디아 불확실성 고조에 기술주 약세"}, {"title": "금값 상승"}]
        kept = m.keywords_in_titles(["기술주 약세", "미국 경제 성장세 둔화", "엔비디아 불확실성"], heads, [1])
        self.assertEqual(kept, ["기술주 약세", "엔비디아 불확실성"])
        self.assertEqual(m.keywords_in_titles(["금값 상승"], heads, [1]), [])
        self.assertEqual(m.keywords_in_titles(["금값 상승"], heads, []), ["금값 상승"])


    def test_market_ai_timer_runs_once_after_close(self):
        root = __import__("pathlib").Path(__file__).resolve().parents[1] / "ops" / "systemd"
        timer = (root / "gaemigtp-us-market-ai.timer").read_text(encoding="utf-8")
        service = (root / "gaemigtp-us-market-ai.service").read_text(encoding="utf-8")
        self.assertIn("OnCalendar=*-*-* 07:10:00 Asia/Seoul", timer)
        self.assertNotIn("01,07:10:00 Asia/Seoul", timer)
        self.assertIn("once by gaemigtp-us-market-ai.timer at 07:10 Korea time", service)
        gateway = (root.parent / "do-gateway" / "gaemi-do-gateway").read_text(encoding="utf-8")
        self.assertIn("grep -Fq 'OnCalendar=*-*-* 07:10:00 Asia/Seoul'", gateway)


    def test_gateway_preserves_schedule_apply_contract(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        # The request file is a reusable operation inbox, not a permanent
        # market-schedule setting. Verify the actual dispatch contract instead.
        workflow = (root / ".github" / "workflows" / "do-gateway.yml").read_text(encoding="utf-8")
        gateway = (root / "ops" / "do-gateway" / "gaemi-do-gateway").read_text(encoding="utf-8")
        self.assertIn('post_action!="apply-ai-schedule"', workflow)
        self.assertIn('req.get("path")!="ops/do-gateway/gaemi-do-gateway"', workflow)
        self.assertIn('gaemi-do-gateway apply-ai-schedule', workflow)
        self.assertIn('apply-ai-schedule)', gateway)
        self.assertIn('systemctl restart gaemigtp-us-market-ai.timer', gateway)
        self.assertIn('GAEMI_AI_SCHEDULE_APPLIED=1', gateway)

if __name__ == "__main__":
    unittest.main()

class CombinedUsCloseTest(unittest.TestCase):
    def test_grouped_close_one_call_and_verified_date(self):
        stamp=dt.datetime(2026,12,24,18,tzinfo=dt.timezone.utc)
        now=dt.datetime(2026,12,25,0,tzinfo=dt.timezone.utc)
        quotes={a:{"at":stamp.timestamp(),"price":100,"change_pct":1,"change":1} for a in m.US_CLOSE_INDEXES}
        articles=[{"title":"뉴욕증시 상승 마감","url":"https://a/close","description":"직접 원인에 대한 구체적인 보도."*10,"published_at":now.isoformat()}]
        calls=[]
        def groq(msg):
            calls.append(msg)
            return {"keywords":["무역 휴전 연장으로 상승"],"lines":["무역 휴전 연장에 매수세가 유입됐다.","원문이 전한 사실이다."],"source_ids":[1]},100
        out=m.analyze_usclose(now=now,quotes=quotes,groq=groq,fetch=lambda _:articles,reader=lambda *a,**k:[])
        self.assertEqual(out["status"],"ok")
        self.assertEqual(len(calls),1)
        self.assertIn("2026-12-24",calls[0])
        self.assertEqual(out["session_date"],"2026-12-24")
        site=m.site_item(out,now.isoformat())
        self.assertEqual(site["related_assets"],list(m.US_CLOSE_INDEXES))
        self.assertEqual(site["market_direction"],"up")
        self.assertIsNone(site["change_pct"])
        for expected,changes in (("down",[-1,-1,-1]),(None,[1,-1,1]),(None,[1,0,1])):
            q={a:{**quotes[a],"change":v,"change_pct":v} for a,v in zip(m.US_CLOSE_INDEXES,changes)}
            result=m.analyze_usclose(now=now,quotes=q,groq=groq,fetch=lambda _:articles,reader=lambda *a,**k:[])
            self.assertEqual(result["status"],"ok")
            self.assertEqual(m.site_item(result,now.isoformat()).get("market_direction"),expected)
        bad=m.analyze_usclose(now=now,quotes=quotes,groq=lambda _:({"keywords":["무역 휴전 연장으로 상승"],"lines":["상승했다."]},1),fetch=lambda _:articles,reader=lambda *a,**k:[])
        self.assertEqual(bad["status"],"invalid")
    def test_collect_indexes_independently(self):
        called=[]
        m.collect(list(m.US_CLOSE_INDEXES)+["gold"],collect_one=lambda a:called.append(a) or 1,sleeper=lambda _:None)
        self.assertEqual(called,["nasdaq","sp500","dow","gold"])

