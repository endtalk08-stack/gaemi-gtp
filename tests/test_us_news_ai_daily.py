import datetime as dt
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from backend import us_news_ai_daily as job

UTC = dt.timezone.utc
# Wednesday 2026-11-25 10:30 New York (00:30 KST Thursday).
RUN_AT = dt.datetime(2026, 11, 25, 15, 30, tzinfo=UTC)


def article(title, hours_ago, url_id, source="연합뉴스", description="요약"):
    return {"title": title, "url": f"https://news.example/{url_id}", "source": source,
            "description": description,
            "published_at": (RUN_AT - dt.timedelta(hours=hours_ago)).isoformat()}


GOOD = {
    "stories": [
        {"type": "reason", "tag": "#AI 메모리 공급 확대",
         "lines": ["마이크론의 AI 메모리 공급 확대 소식이 전해졌어요.",
                   "데이터센터 고객사의 수요와 맞물려 메모리 업황 기대를 키우는 내용이에요."],
         "hashtags": ["#HBM", "#데이터센터"], "source_ids": [1]},
        {"type": "issue", "tag": "#차세대 HBM 기술 경쟁",
         "lines": ["메모리 업체들이 차세대 HBM 기술 개발 경쟁을 이어가고 있어요.",
                   "기술 전환 속도와 공급 능력이 관련 기업들의 중장기 경쟁력에 영향을 줄 수 있어요."],
         "hashtags": ["#반도체산업"], "source_ids": [2]}
    ],
    "company_profile": "마이크론은 HBM과 D램 등 메모리 반도체를 만드는 미국 기업이에요."
}
NEWS = {
    "stories": [
        {"type": "issue", "tag": "#AI 광고 심의",
         "lines": ["공정위가 아이폰 AI 기능 광고를 심의한다는 소식이 있어요.",
                   "AI 기능 설명과 실제 제공 범위가 쟁점이 될 수 있어요."],
         "hashtags": ["#애플인텔리전스"], "source_ids": [1]}
    ],
    "company_profile": "애플은 아이폰과 맥, 서비스를 만드는 미국 기술 기업이에요."
}

class SelectArticlesTest(unittest.TestCase):
    def test_keeps_only_recent_titles_naming_the_company(self):
        stock = {"name": "마이크론 테크놀로지", "symbol": "MU"}
        raw = [
            article("[미국 특징주] 마이크론, HBM 시장서 도전 직면", 3, 1),
            article("코스피·코스닥 동반 급등…외국인 저가 매수", 1, 2),          # no company in title
            article("Micron raises outlook", 5, 3, source="Reuters"),
            article("마이크론 전날 장 마감 전 기사", 20, 4),                    # before Tuesday's close
            article("마이크론, 장기 공급계약 확대", 2, 1),                       # duplicate URL
        ]
        with patch.object(job, "title_terms", return_value={"마이크론", "micron", "mu"}):
            picked = job.select_articles(stock, raw, now=RUN_AT)
        self.assertEqual([a["title"] for a in picked],
                         ["[미국 특징주] 마이크론, HBM 시장서 도전 직면", "Micron raises outlook"])

    def test_window_starts_at_the_previous_us_close(self):
        # Wednesday 10:30 NY -> Tuesday 16:00 NY.
        self.assertEqual(job.previous_close(RUN_AT).astimezone(UTC),
                         dt.datetime(2026, 11, 24, 21, 0, tzinfo=UTC))
        # Monday 10:30 NY -> Friday 16:00 NY (weekend news included).
        monday = dt.datetime(2026, 11, 30, 15, 30, tzinfo=UTC)
        self.assertEqual(job.previous_close(monday).astimezone(UTC),
                         dt.datetime(2026, 11, 27, 21, 0, tzinfo=UTC))
        # Friday after Thanksgiving -> Wednesday 16:00 NY.
        friday = dt.datetime(2026, 11, 27, 15, 30, tzinfo=UTC)
        self.assertEqual(job.previous_close(friday).astimezone(UTC),
                         dt.datetime(2026, 11, 25, 21, 0, tzinfo=UTC))

    def test_short_names_do_not_match_inside_other_words(self):
        self.assertFalse(job.title_names("릴리바이레드 '러브빔 치크밤', 올리브영 어워즈 1위", "릴리"))
        self.assertTrue(job.title_names("일라이 릴리, 비만약 판매 호조", "릴리"))
        self.assertTrue(job.title_names("메타가 AI 안경 신제품 공개", "메타"))
        self.assertFalse(job.title_names("메타버스 플랫폼 투자 확대", "메타"))
        self.assertTrue(job.title_names("Lilly raises guidance", "lilly"))


class ValidateTest(unittest.TestCase):
    def test_reason_and_issue_can_be_returned_together(self):
        self.assertEqual(job.validate(GOOD, 3), [])

    def test_issue_only_is_valid(self):
        self.assertEqual(job.validate(NEWS, 3), [])

    def test_empty_stories_means_no_article_not_invalid(self):
        self.assertEqual(job.validate({"stories": [], "company_profile": ""}, 3), [])

    def test_invalid_story_shapes_are_rejected(self):
        cases = [
            {**GOOD, "stories": [{**GOOD["stories"][0], "tag": ""}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "lines": ["한 문장만 있어요."]}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "source_ids": [9]}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "type": "maybe"}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "hashtags": "HBM"}]},
            {**GOOD, "company_profile": "x"},
        ]
        for result in cases:
            self.assertTrue(job.validate(result, 3), result)

    def test_representative_tag_preserves_natural_word_spacing(self):
        result = {**NEWS, "stories": [{**NEWS["stories"][0], "tag": "AI   메모리 공급 확대"}]}
        self.assertEqual(job.validate(result, 3), [])
        self.assertEqual(result["stories"][0]["tag"], "#AI 메모리 공급 확대")

    def test_representative_tag_is_limited_to_40_characters(self):
        result = {**NEWS, "stories": [{**NEWS["stories"][0], "tag": "AI" + "memory" * 20}]}
        self.assertEqual(job.validate(result, 3), [])
        self.assertEqual(len(result["stories"][0]["tag"]), 40)
        self.assertTrue(result["stories"][0]["tag"].startswith("#"))

    def test_more_than_two_model_stories_are_reduced_to_one_per_type(self):
        result = {**GOOD, "stories": [
            GOOD["stories"][0],
            {**GOOD["stories"][0], "tag": "#중복원인뉴스"},
            GOOD["stories"][1],
            {**GOOD["stories"][1], "tag": "#중복이슈뉴스"},
        ]}
        self.assertEqual(job.validate(result, 3), [])
        self.assertEqual([story["type"] for story in result["stories"]], ["reason", "issue"])
        self.assertEqual(len(result["stories"]), 2)

    def test_business_numbers_are_allowed_in_news_body(self):
        result = {**NEWS, "stories": [{**NEWS["stories"][0],
            "lines": ["회사는 생산능력을 20% 늘릴 계획이라고 발표했어요.",
                      "이번 투자는 차세대 제품 공급 확대를 위한 조치예요."]}]}
        self.assertEqual(job.validate(result, 3), [])


class MarketNumberTest(unittest.TestCase):
    def test_market_numbers_are_rejected_but_business_numbers_are_kept(self):
        rejected = [
            "주가가 오늘 3.5% 올랐어요.", "오늘 3.5% 상승했어요.",
            "전일 대비 -2퍼센트 하락했어요.", "현재 주가는 150달러예요.",
            "주가는 $1,000에 거래되고 있어요.",
            "매출이 20% 늘었고, 주가는 3% 상승했어요.",
        ]
        allowed = [
            "매출이 20% 증가했어요.", "생산능력이 20% 상승했어요.",
            "영업이익률은 30%예요.", "투자 규모가 20억 달러예요.",
            "관세가 10% 올랐어요.", "목표 주가를 200달러로 높였어요.",
        ]
        for line in rejected:
            with self.subTest(line=line):
                result = {**NEWS, "stories": [{**NEWS["stories"][0],
                          "lines": [line, "신제품의 시장 경쟁력에 영향을 줄 수 있어요."]}]}
                self.assertIn("story_0_market_numbers", job.validate(result, 1))
        for line in allowed:
            with self.subTest(line=line):
                self.assertFalse(job.repeats_market_numbers(line))

    def test_retry_explains_the_rejected_numbers(self):
        raw = [article("애플, 신제품 출시", 1, 1)]
        bad = {**NEWS, "stories": [{**NEWS["stories"][0],
               "lines": ["주가는 3% 올랐어요.", "신제품 판매에 대한 기대가 커졌어요."]}]}
        messages = []
        def groq(message):
            messages.append(message)
            return (bad if len(messages) == 1 else NEWS), 100
        with patch.object(job, "title_terms", return_value={"애플"}):
            status, result, _, tokens, diag = job.analyze_stock(
                {"symbol": "AAPL", "name": "애플", "change_pct": 3}, {},
                fetch=lambda *a, **k: raw, reader=lambda *a, **k: [], groq=groq, now=RUN_AT)
        self.assertEqual((status, tokens, diag["attempts"]), ("ok", 200, 2))
        self.assertIn("story_0_market_numbers", messages[1])
        self.assertIn("keywords 정확히 1개, lines 정확히 3개", messages[1])
        self.assertEqual(result["stories"], NEWS["stories"])

    def test_two_invalid_responses_are_not_published(self):
        raw = [article("애플, 신제품 출시", 1, 1)]
        bad = {**NEWS, "stories": [{**NEWS["stories"][0],
               "lines": ["주가는 3% 올랐어요.", "신제품 판매에 대한 기대가 커졌어요."]}]}
        with patch.object(job, "title_terms", return_value={"애플"}):
            status, result, *_ = job.analyze_stock(
                {"symbol": "AAPL", "name": "애플"}, {}, fetch=lambda *a, **k: raw,
                reader=lambda *a, **k: [], groq=lambda message: (bad, 100), now=RUN_AT)
        self.assertEqual((status, result), ("invalid", None))


class SingleStockTest(unittest.TestCase):
    def test_apple_only_without_writes_or_uploads(self):
        stocks = [{"symbol": "NVDA", "name": "엔비디아"}, {"symbol": "AAPL", "name": "애플"}]
        seen = []
        def analyze(stock, profiles, **kwargs):
            seen.append(stock["symbol"])
            return "ok", NEWS, [], 100, {"attempts": 1}
        with patch.object(job, "read_state", return_value={}), \
             patch.object(job, "read_manual_intros", return_value={}), \
             patch.object(job, "write_state") as write, \
             patch.object(job, "upload_json") as upload:
            outcome = job.test_single_stock("aapl", now=RUN_AT, top20=lambda: stocks, analyze=analyze)
        self.assertEqual(seen, ["AAPL"])
        self.assertEqual(outcome["stories"], NEWS["stories"])
        self.assertFalse(outcome["published"])
        write.assert_not_called()
        upload.assert_not_called()

    def test_no_evidence_returns_empty_stories(self):
        with patch.object(job, "read_state", return_value={}), \
             patch.object(job, "read_manual_intros", return_value={}):
            outcome = job.test_single_stock("AAPL", now=RUN_AT,
                top20=lambda: [{"symbol": "AAPL", "name": "애플"}],
                analyze=lambda *a, **kw: ("no_news", None, [], None, {"articles": 0}))
        self.assertEqual(outcome["stories"], [])
        self.assertEqual(outcome["status"], "no_news")

    def test_missing_symbol_does_not_call_model(self):
        with patch.object(job, "analyze_stock") as analyze:
            with self.assertRaisesRegex(ValueError, "missing_from_current_top20"):
                job.test_single_stock("AAPL", top20=lambda: [], analyze=analyze)
        analyze.assert_not_called()


class CallGroqTest(unittest.TestCase):
    def test_retries_once_after_rate_limit(self):
        calls, waits = [], []
        body = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(GOOD)}}],
                "usage": {"total_tokens": 2500}}

        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(request, timeout):
            calls.append(request)
            if len(calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 429, "rate", {"retry-after": "20"}, None)
            return Response(json.dumps(body).encode())

        result, tokens = job.call_groq("msg", api_key="k", opener=opener, sleeper=waits.append)
        self.assertEqual(result, GOOD)
        self.assertEqual(tokens, 2500)
        self.assertEqual(waits, [20.0])
        payload = json.loads(calls[0].data)
        self.assertEqual(payload["response_format"]["type"], "json_schema")


class MarketWrapOnlyTest(unittest.TestCase):
    def test_type_none_publishes_nothing(self):
        stock = {"rank": 3, "symbol": "ANT", "name": "앤트로픽"}
        raw = [article("[속보] 미국 뉴욕 증시 기술주 혼조…테슬라·앤트로픽 상승", 1, 7)]
        none = {"stories": [], "company_profile": ""}
        with patch.object(job, "title_terms", return_value={"앤트로픽"}):
            status, result, articles, tokens, diag = job.analyze_stock(
                stock, {}, fetch=lambda *a, **k: raw, reader=lambda *a, **k: [],
                groq=lambda message: (none, 900), now=RUN_AT)
        self.assertEqual((status, result, tokens), ("no_news", None, 900))
        self.assertEqual(diag["attempts"], 1)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.state_path = Path(tempfile.mkdtemp()) / "state.json"
        self.uploads = []
        self.sleeps = []
        self.stocks = [
            {"rank": 1, "symbol": "MU", "name": "마이크론 테크놀로지", "price": 621.1, "change_pct": 6.26,
             "reference_close_date": "2026-11-24"},
            {"rank": 2, "symbol": "SNDK", "name": "샌디스크", "price": 75.0, "change_pct": 10.2,
             "reference_close_date": "2026-11-24"},
        ]

    def analyze(self, stock, profiles):
        if stock["symbol"] == "SNDK":
            return "no_news", None, [], None, {"articles": 0}
        articles = [{"title": "마이크론, 장기 공급계약 확대", "url": "https://news.example/1",
                     "source": "제민일보", "_published": RUN_AT}]
        return "ok", GOOD, articles, 2586, {"articles": 1, "bodies": 1, "attempts": 1}

    def run_job(self, **kw):
        kw.setdefault("previous", lambda: [])
        return job.run(RUN_AT, top20=lambda: self.stocks, analyze=self.analyze,
                       upload=lambda payload, key: self.uploads.append((key, payload)),
                       state_path=self.state_path, sleeper=self.sleeps.append,
                       manual_path=self.state_path.parent / "no-manual.json", **kw)

    def test_earlier_24h_analyses_stay_after_the_new_ones(self):
        earlier = [
            {"symbol": "MU", "status": "ok", "generated_at": (RUN_AT - dt.timedelta(hours=10)).isoformat(),
             "stories": [{"tag": "#HBM 공급 확대"}]},
            {"symbol": "ANT", "status": "ok", "generated_at": (RUN_AT - dt.timedelta(hours=20)).isoformat(),
             "stories": [{"tag": "#나스닥100 편입 전망"}]},
            {"symbol": "NVDA", "status": "ok", "generated_at": (RUN_AT - dt.timedelta(hours=30)).isoformat()},
            {"symbol": "AMD", "status": "no_news", "generated_at": (RUN_AT - dt.timedelta(hours=1)).isoformat()},
        ]
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            self.run_job(previous=lambda: earlier)
        final = [p for key, p in self.uploads if key == "news/ai/us/TOP20.json"][-1]
        self.assertEqual([(i["symbol"], i["status"]) for i in final["items"]],
                         [("MU", "ok"), ("SNDK", "no_news"), ("MU", "ok"), ("ANT", "ok")])   # new first, then kept
        self.assertEqual(final["counts"], {"ok": 1, "no_news": 1})                            # this run only

    def test_publishes_each_stock_and_the_top20_list(self):
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            outcome = self.run_job()
        self.assertEqual(outcome["counts"], {"ok": 1, "no_news": 1})
        # Intros at start, MU (new intro published), the list right after MU, then the final list.
        self.assertEqual([key for key, _ in self.uploads],
                         ["news/ai/us/PROFILES.json", "news/ai/us/PROFILES.json", "news/ai/us/MU.json",
                          "news/ai/us/TOP20.json", "news/ai/us/TOP20.json"])
        self.assertEqual(self.uploads[0][1]["items"], {})
        self.assertEqual(self.uploads[1][1]["items"]["MU"], {"intro": GOOD["company_profile"], "source": "ai"})
        self.uploads = self.uploads[2:]
        self.assertFalse(self.uploads[1][1]["complete"])
        self.assertTrue(self.uploads[2][1]["complete"])
        mu = self.uploads[0][1]
        self.assertEqual([story["type"] for story in mu["stories"]], ["reason", "issue"])
        self.assertEqual(mu["stories"][0]["tag"], "#AI 메모리 공급 확대")
        self.assertEqual(mu["change_pct"], 6.26)                      # number from Kiwoom, not the model
        self.assertEqual(mu["stories"][0]["sources"][0]["url"], "https://news.example/1")   # stored, not shown
        self.assertEqual(len(mu["stories"]), 2)
        self.assertEqual(mu["diagnostics"], {"articles": 1, "bodies": 1, "attempts": 1})
        top = self.uploads[2][1]
        self.assertEqual([i["symbol"] for i in top["items"]], ["MU", "SNDK"])
        self.assertEqual(top["items"][1]["status"], "no_news")
        self.assertEqual(self.sleeps, [180])
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["last_day"], "2026-11-25")
        self.assertIn("MU", state["profiles"])                         # company line reused next time

    def test_runs_once_per_day(self):
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            self.run_job()
            self.uploads.clear()
            self.assertEqual(self.run_job()["status"], "already_ran")
        self.assertEqual(self.uploads, [])

    def test_day_is_reserved_before_any_analysis(self):
        def boom(stock, profiles):
            self.assertEqual(json.loads(self.state_path.read_text())["last_day"], "2026-11-25")
            raise RuntimeError("groq down")
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            job.run(RUN_AT, top20=lambda: self.stocks, analyze=boom,
                    upload=lambda payload, key: self.uploads.append((key, payload)),
                    state_path=self.state_path, sleeper=self.sleeps.append,
                    manual_path=self.state_path.parent / "no-manual.json")
        self.assertEqual([key for key, _ in self.uploads], ["news/ai/us/PROFILES.json", "news/ai/us/TOP20.json"])

    def test_hand_edited_intro_wins_and_is_never_overwritten(self):
        manual = self.state_path.parent / "intros.json"
        manual.write_text(json.dumps({"MU": "마이크론은 메모리 반도체를 만드는 회사예요.", "bad sym": "x"}),
                          encoding="utf-8")
        seen = {}

        def analyze(stock, profiles):
            seen[stock["symbol"]] = profiles.get(stock["symbol"])
            return self.analyze(stock, profiles)
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            job.run(RUN_AT, top20=lambda: self.stocks, analyze=analyze,
                    upload=lambda payload, key: self.uploads.append((key, payload)),
                    state_path=self.state_path, sleeper=self.sleeps.append, manual_path=manual)
        self.assertEqual(seen["MU"], "마이크론은 메모리 반도체를 만드는 회사예요.")   # model is told to reuse it
        profiles = [payload for key, payload in self.uploads if key == "news/ai/us/PROFILES.json"]
        self.assertEqual(len(profiles), 1)                         # no "new intro" republish for MU
        self.assertEqual(profiles[0]["items"],
                         {"MU": {"intro": "마이크론은 메모리 반도체를 만드는 회사예요.", "source": "manual"}})

    def test_industry_is_given_to_the_model(self):
        message = job.build_user_message(dict(self.stocks[0], industry="반도체"), [])
        self.assertIn("업종: 반도체", message)

    def test_skips_holidays_and_weekends(self):
        thanksgiving = dt.datetime(2026, 11, 26, 15, 30, tzinfo=UTC)
        saturday = dt.datetime(2026, 11, 28, 15, 30, tzinfo=UTC)
        self.assertIsNone(job.us_trading_day(thanksgiving))
        self.assertIsNone(job.us_trading_day(saturday))
        self.assertEqual(job.us_trading_day(RUN_AT), dt.date(2026, 11, 25))


class OneKeywordPromptTrialTest(unittest.TestCase):
    def test_accepts_one_keyword_and_rejects_extra_keyword_or_hashtag(self):
        import importlib.util
        path = Path(__file__).resolve().parents[1] / 'ops/do-gateway/test_us_ai_one_keyword_20261203.py'
        spec = importlib.util.spec_from_file_location('one_keyword_trial', path)
        trial = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(trial)
        result = {'headline_keyword': '목표가 상향', 'keywords': ['목표가 상향'],
                  'lines': ['증권사가 목표가를 높였어요.', '실적 전망을 반영한 평가예요.', '반도체를 만드는 회사예요.'],
                  'confidence': 'high', 'source_ids': [1]}
        self.assertEqual(trial.validate_result(result, 1), [])
        longer = dict(result, keywords=['마이크론 커버드콜 ETF'], headline_keyword='마이크론 커버드콜 ETF')
        self.assertEqual(trial.validate_result(longer, 1), [])
        numeric = dict(result, keywords=['나스닥100 편입 전망'], headline_keyword='나스닥100 편입 전망',
                       lines=['나스닥100 편입이 예상된다는 소식이에요.', '기사에서는 100억 달러 규모의 수요를 예상했어요.', '인공지능 모델을 개발하는 기업이에요.'])
        self.assertEqual(trial.validate_result(numeric, 1), [])
        approved = json.loads((path.parents[2] / 'backend/data/us/stock_move_analysis_prompt.json').read_text())
        self.assertEqual(approved['system_prompt'], trial.PROMPT)
        self.assertEqual(approved['response_schema'], trial.SCHEMA)
        self.assertTrue(trial.validate_result(dict(result, keywords=['목표가 상향', '서버 수요']), 1))
        self.assertTrue(trial.validate_result(dict(result, hashtags=['#반도체']), 1))
        self.assertTrue(trial.validate_result(dict(result, headline_keyword='공급 확대'), 1))
        self.assertTrue(trial.validate_result(dict(result, lines=['발표했습니다.'] * 3), 1))




class ApprovedPromptTest(unittest.TestCase):
    """The daily job uses the owner-approved one-keyword prompt saved in backend/data."""

    def stock(self):
        return {"rank": 1, "symbol": "ANT", "name": "앤스로픽", "price": 91.78, "change_pct": 2.8}

    def articles(self, stock, raw, now=None):
        return [{"title": "앤트로픽 기업가치 전망", "url": "https://example.com/1", "_published": dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc),
                 "source": "x"}]

    def run_one(self, answers):
        calls = []

        def groq(message):
            calls.append(message)
            return answers[min(len(calls), len(answers)) - 1], 100
        with patch.object(job, "select_articles", self.articles), patch.object(job, "attach_bodies", lambda a, reader=None: a):
            out = job.analyze_stock(self.stock(), {"ANT": "앤스로픽은 AI 모델을 만드는 회사예요."}, fetch=lambda *a, **k: [{}], groq=groq)
        return out, calls

    def test_prompt_is_the_saved_approved_one(self):
        saved = json.loads(job.APPROVED_PROMPT_PATH.read_text(encoding="utf-8"))
        self.assertEqual((job.SYSTEM_PROMPT, job.RESPONSE_SCHEMA), (saved["system_prompt"], saved["response_schema"]))
        self.assertIn("keywords는 정확히 1개", job.SYSTEM_PROMPT)

    def test_high_confidence_becomes_one_keyword_story(self):
        answer = json.loads((Path(__file__).parent / "fixtures" / "us_ai_ant_one_keyword_20261203.json").read_text(encoding="utf-8"))
        (status, result, articles, tokens, diag), _ = self.run_one([answer])
        self.assertEqual(status, "ok")
        payload = job.stock_payload(self.stock(), dt.date(2026, 12, 3), dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc),
                                    status=status, result=result, articles=articles, tokens=tokens)
        self.assertEqual([s["tag"] for s in payload["stories"]], ["#나스닥100 편입 전망"])
        self.assertEqual(payload["stories"][0]["lines"], answer["lines"][:2])
        self.assertEqual((payload["headline_keyword"], payload["keywords"], payload["confidence"]),
                         ("나스닥100 편입 전망", ["나스닥100 편입 전망"], "high"))
        self.assertEqual(payload["lines"], answer["lines"][:2] + ["앤스로픽은 AI 모델을 만드는 회사예요."])

    def test_low_confidence_is_no_news_and_bad_shape_retries(self):
        low = {"headline_keyword": "", "keywords": ["실적"], "lines": [job.NO_NEWS_LINE, "b" * 10, "c" * 10],
               "confidence": "low", "source_ids": []}
        (status, *_), _ = self.run_one([low])
        self.assertEqual(status, "no_news")
        two = {"headline_keyword": "a", "keywords": ["a", "b"], "lines": ["x" * 10] * 3, "confidence": "high", "source_ids": [1]}
        (status, *_), calls = self.run_one([two, two])
        self.assertEqual((status, len(calls)), ("invalid", 2))
        self.assertIn("keyword", calls[1])


if __name__ == "__main__":
    unittest.main()


class Top50Tests(unittest.TestCase):
    def top20(self):
        return [{"rank": i, "symbol": f"S{i}", "name": f"종목{i}", "price": 10.0, "change_pct": 1.0,
                 "reference_close_date": "2026-12-03", "industry": ""} for i in range(1, 21)]

    def write_top100(self, folder, symbols):
        path = Path(folder) / "top100.json"
        path.write_text(json.dumps({"items": [{"rank": i, "symbol": s, "name": "n" + s}
                                              for i, s in enumerate(symbols, 1)]}), encoding="utf-8")
        return path

    def test_adds_ranks_21_to_50_without_prices(self):
        with tempfile.TemporaryDirectory() as folder:
            symbols = [f"S{i}" for i in range(1, 21)] + [f"X{i}" for i in range(21, 101)]
            rows = job.extend_to_top50(self.top20(), path=self.write_top100(folder, symbols))
        self.assertEqual(len(rows), 50)
        self.assertEqual(rows[20]["symbol"], "X21")
        self.assertEqual(rows[-1]["symbol"], "X50")
        self.assertIsNone(rows[20]["change_pct"])
        self.assertEqual(rows[0]["change_pct"], 1.0)

    def test_one_share_class_per_company_and_still_fifty(self):
        with tempfile.TemporaryDirectory() as folder:
            symbols = [f"S{i}" for i in range(1, 21)] + ["GOOGL", "GOOG"] + [f"X{i}" for i in range(23, 101)]
            rows = job.extend_to_top50(self.top20(), path=self.write_top100(folder, symbols))
        found = [r["symbol"] for r in rows]
        self.assertIn("GOOGL", found)
        self.assertNotIn("GOOG", found)
        self.assertEqual(len(rows), 50)

    def test_missing_top100_file_keeps_top20(self):
        rows = job.extend_to_top50(self.top20(), path=Path("/nonexistent/top100.json"))
        self.assertEqual(len(rows), 20)

    def test_unknown_change_is_not_called_flat(self):
        message = job.build_user_message({"name": "인텔", "symbol": "INTC", "change_pct": None}, [])
        self.assertIn("오늘 움직임: 확인 안 됨", message)
        self.assertNotIn("보합", message)


class CollectTests(unittest.TestCase):
    def test_new_and_stored_news_are_kept_for_24_hours(self):
        stored = [
            {**job.news_item(article("어제 저녁 기사", 20, 1), RUN_AT - dt.timedelta(hours=20))},
            {**job.news_item(article("이틀 전 기사", 30, 2), RUN_AT - dt.timedelta(hours=30))},
        ]
        fresh = [job.news_item(article("방금 기사", 1, 3), RUN_AT),
                 job.news_item(article("어제 저녁 기사", 20, 1), RUN_AT)]
        items = job.merge_news(stored, fresh, RUN_AT)
        self.assertEqual([i["title"] for i in items], ["방금 기사", "어제 저녁 기사"])
        # The first collection time of a stored link is kept.
        self.assertEqual(items[1]["collected_at"], (RUN_AT - dt.timedelta(hours=20)).isoformat())

    def test_undated_article_ages_by_collection_time(self):
        old = {"title": "날짜 없음", "url": "https://news.example/x", "published_at": "",
               "collected_at": (RUN_AT - dt.timedelta(hours=25)).isoformat()}
        new = {**old, "url": "https://news.example/y", "collected_at": RUN_AT.isoformat()}
        self.assertEqual([i["url"] for i in job.merge_news([old, new], [], RUN_AT)],
                         ["https://news.example/y"])

    def test_collect_stock_uploads_the_original_shape(self):
        uploads = []
        count = job.collect_stock(
            {"symbol": "MU", "name": "마이크론"},
            fetch=lambda name, **kw: [article("마이크론 기사", 2, 9), {"title": "링크 없음"}],
            read_stored=lambda symbol: [], upload=lambda p, k: uploads.append((p, k)), now=RUN_AT)
        self.assertEqual(count, 1)
        payload, key = uploads[0]
        self.assertEqual(key, "news/stocks/us/MU.json")
        self.assertEqual(payload["source"], "existing_us_stock_news")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(set(payload["items"][0]),
                         {"title", "description", "url", "published_at", "source", "collected_at"})

    def test_collect_runs_every_stock_ten_seconds_apart_and_survives_errors(self):
        stocks = [{"symbol": s, "name": s} for s in ("A", "B", "C")]
        sleeps = []

        def one(stock, now=None):
            if stock["symbol"] == "B":
                raise RuntimeError("boom")
            return 3

        counts = job.collect(top20=lambda: stocks, collect_one=one, sleeper=sleeps.append)
        self.assertEqual(counts, {"ok": 2, "empty": 0, "failed": 1})
        self.assertEqual(sleeps, [10, 10])
