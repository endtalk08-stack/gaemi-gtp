import datetime as dt
import unittest
from unittest.mock import Mock

from backend import kr_market_close_ai as kr, us_market_ai as us


NOW = dt.datetime(2026, 12, 21, 16, 10, tzinfo=us.KST)
STAMP = NOW.replace(hour=15, minute=30).timestamp()
ROW = {"price": 2000, "change": 20, "change_pct": 1, "at": STAMP}
NEWS = {"title": "코스피·코스닥, 외국인 매수에 상승 마감",
        "published_at": NOW.replace(hour=15, minute=40).isoformat(),
        "url": "https://example.com/close"}


class KoreanMarketClose(unittest.TestCase):
    def test_closed_days_do_not_query_or_publish_even_if_quote_looks_fresh(self):
        for day in (dt.datetime(2026, 12, 31, 16, 10, tzinfo=us.KST),
                    dt.datetime(2027, 1, 1, 16, 10, tzinfo=us.KST)):
            quote, upload, analyze = Mock(), Mock(), Mock()
            self.assertFalse(kr.current_close({**ROW, "at": day.replace(hour=15, minute=30).timestamp()}, day))
            self.assertEqual(kr.run(include_fx=False, now=day, quotes=quote, upload=upload, analyze=analyze), {})
            quote.assert_not_called()
            upload.assert_not_called()
            analyze.assert_not_called()

    def test_only_fresh_same_day_close(self):
        self.assertTrue(kr.current_close(ROW, NOW))
        self.assertTrue(kr.current_close({**ROW, "at": STAMP * 1000}, NOW))
        self.assertFalse(kr.current_close({**ROW, "at": STAMP - 86400}, NOW))
        self.assertFalse(kr.current_close({**ROW, "at": STAMP - 60}, NOW))
        self.assertFalse(kr.current_close({**ROW, "at": None}, NOW))
        self.assertFalse(kr.current_close({**ROW, "change_pct": float("nan")}, NOW))

    def test_transient_provider_failure_cannot_publish_yesterday(self):
        collect, analyze, upload = Mock(), Mock(), Mock()
        result = kr.run(include_fx=False, now=NOW, quotes=lambda _: dict.fromkeys(kr.ASSETS, {**ROW, "at": STAMP - 86400}),
                        collect=collect, analyze=analyze, upload=upload)
        self.assertEqual(result, dict.fromkeys(kr.ASSETS, "no_current_close"))
        for fn in (collect, analyze, upload):
            fn.assert_not_called()
        for moment in (NOW.replace(hour=14), NOW - dt.timedelta(days=1)):
            quote = Mock()
            self.assertEqual(kr.run(include_fx=False, now=moment, quotes=quote), {})
            quote.assert_not_called()

    def test_uses_only_today_and_reuses_no_reason_validation(self):
        upload, collect, sleep, ai = Mock(), Mock(), Mock(), Mock(return_value=(
            {"keywords": [], "lines": [], "source_ids": []}, 7))
        yesterday = {**NEWS, "published_at": (NOW - dt.timedelta(days=1)).isoformat()}
        def analyze(asset, *, now, quotes, fetch):
            return us.analyze(asset, now=now, quotes=quotes, fetch=fetch, reader=lambda *a, **kw: [], groq=ai)
        status = kr.run(include_fx=False, now=NOW, quotes=lambda _: dict.fromkeys(kr.ASSETS, ROW),
                        collect=collect, analyze=analyze, read=lambda _: [yesterday, NEWS],
                        sleeper=sleep, upload=upload, clock=lambda: NOW)
        self.assertEqual(status, dict.fromkeys(kr.ASSETS, "no_reason"))
        self.assertEqual(ai.call_count, 2)
        self.assertTrue(all("[2]" not in call.args[0] for call in ai.call_args_list))
        sleep.assert_called_once_with(us.PACE_SECONDS)
        self.assertEqual(upload.call_args.args[1], kr.MARKET_KEY)
        self.assertEqual(upload.call_args.args[0]["items"], [])

    def test_one_valid_market_is_published_to_the_separate_key(self):
        upload = Mock()
        def analyze(asset, **_):
            return {"status": "ok", "asset": asset, "name": "코스피", "quote": ROW, "headlines": [NEWS],
                    "keywords": ["외국인 매수로 상승"], "lines": ["코스피가 상승했다.", "외국인 매수가 이어졌다."],
                    "source_ids": [1]}
        statuses = kr.run(include_fx=False, now=NOW, quotes=lambda _: {"kospi": ROW}, collect=Mock(), analyze=analyze,
                          read=lambda _: [NEWS], upload=upload, clock=lambda: NOW)
        self.assertEqual(statuses, {"kospi": "ok", "kosdaq": "no_current_close"})
        payload, key = upload.call_args.args
        self.assertNotEqual(key, us.MARKET_KEY)
        self.assertEqual([row["asset"] for row in payload["items"]], ["kospi"])
        self.assertEqual(payload["items"][0]["article_format"], "market_free_summary")
        self.assertNotIn("kospi", us.DEFAULT_ASSETS)
        self.assertNotIn("kosdaq", us.DEFAULT_ASSETS)


def fx_news(description, url="https://example.com/market-close", **overrides):
    return {"title":"원·달러 환율 주간 거래 마감", "description":description,
            "published_at": NOW.replace(hour=15, minute=40).isoformat(), "url":url, **overrides}


class SeoulFxClose(unittest.TestCase):
    def setUp(self):
        self.news = [
            fx_news("이날 서울 외환시장에서 원·달러 환율의 주간 거래 종가는 전 거래일보다 4.2원 오른 1,422.6원으로 집계됐다."),
            fx_news("달러-원 환율은 오후 3시 30분 기준 전일 주간 종가보다 4.2원 오른 1422.6원에 마감했다.",
                    "https://another.example/article"),
        ]

    def test_exact_close_pair_and_prior_close_not_us_or_live(self):
        close = kr.fx_close_quote(self.news, NOW)
        self.assertEqual(close, {"price":1422.6, "change":4.2,
            "change_pct":round(4.2/1418.4*100, 4),
            "at":STAMP, "session":"seoul_1530_close"})
        self.assertIn("전 거래일 주간 종가 대비", us.quote_context("usdkrw", close))
        reversed_report = fx_news("서울 외환시장에서 원·달러 환율 주간 종가(오후 3시30분 기준)는 1,422.6원을 기록했다. 전 거래일 대비 4.2원 상승한 수치다.")
        self.assertEqual(kr.fx_report_pair(reversed_report), kr.fx_report_pair(self.news[0]))

    def test_skips_ambiguous_conflicting_or_wrong_session_quotes(self):
        for row in [
            fx_news("원·달러 환율은 오전 6시 전날 주간 거래 종가(오후 3시30분 기준)보다 4.2원 오른 1422.6원으로 집계됐다."),
            fx_news("원·달러 환율은 오후 4시 기준 전 거래일보다 4.2원 오른 1422.6원이다."),
            fx_news("지난 3일 원·달러 환율 주간 거래 종가는 전 거래일보다 4.2원 오른 1422.6원이었다."),
            fx_news("원·달러 환율 주간 종가는 전 거래일보다 4.2원 오른 1422원대에 마감했다."),
        ]:
            self.assertIsNone(kr.fx_report_pair(row))
        self.assertIsNone(kr.fx_close_quote(self.news[:1], NOW))
        self.assertIsNone(kr.fx_close_quote([self.news[0], {**self.news[0], "url":"https://m.example.com/other"}], NOW))
        self.assertIsNone(kr.fx_close_quote(self.news + [fx_news(
            "원·달러 환율 주간 종가는 전 거래일보다 2.1원 오른 1,420.5원으로 집계됐다.",
            "https://conflict.example/market")], NOW))

    def test_default_korean_job_uses_stored_fx_close_without_extra_quote_or_collect(self):
        upload, collect = Mock(), Mock()
        quotes = Mock(return_value={"usdkrw":{"price":1400, "change":-20,
            "change_pct":-1, "at":NOW.timestamp()}})
        yesterday = {**self.news[0], "published_at":(NOW-dt.timedelta(days=1)).isoformat()}
        morning = {**self.news[0], "published_at":NOW.replace(hour=9).isoformat()}
        future = {**self.news[0], "published_at":NOW.replace(hour=17).isoformat()}
        read = Mock(return_value=self.news + [morning, yesterday, future])
        def analyze(asset, *, now, quotes, fetch):
            self.assertEqual(asset, "usdkrw")
            self.assertEqual(fetch(asset), self.news)
            self.assertEqual(quotes[asset]["price"],1422.6)
            self.assertGreater(quotes[asset]["change_pct"],0)
            return {"status":"ok","asset":asset,"name":"달러 환율","quote":quotes[asset],
                    "headlines":self.news, "keywords":["달러 매수세로 상승"],
                    "lines":["달러 환율은 달러 매수세로 상승했다."],"source_ids":[1]}
        statuses = kr.run(now=NOW, quotes=quotes, collect=collect, read=read,
                          analyze=analyze, upload=upload, clock=lambda:NOW)
        self.assertEqual(statuses["usdkrw"],"ok")
        quotes.assert_called_once_with(("kospi","kosdaq"))
        collect.assert_not_called()
        payload, key = upload.call_args.args
        self.assertEqual(key, kr.MARKET_KEY)
        self.assertEqual(len(payload["items"]), 1)
        item = payload["items"][0]
        self.assertEqual(item["quote_session"],"seoul_1530_close")
        self.assertEqual(item["session_date"],"2026-12-21")

    def test_missing_close_never_uses_live_quote(self):
        analyze, upload = Mock(), Mock()
        statuses = kr.run(now=NOW, quotes=lambda _:{"usdkrw":{**ROW,"at":NOW.timestamp()}},
                          read=lambda _:self.news[:1], analyze=analyze, upload=upload)
        self.assertEqual(statuses["usdkrw"],"no_current_close")
        analyze.assert_not_called()
        upload.assert_not_called()


    def test_indexes_are_published_before_the_optional_fx_analysis(self):
        snapshots = []
        def upload(payload, key):
            snapshots.append([item["asset"] for item in payload["items"]])
        def read(asset):
            return self.news if asset == "usdkrw" else [NEWS]
        def analyze(asset, **kwargs):
            if asset == "usdkrw":
                self.assertEqual(snapshots, [["kospi", "kosdaq"]])
                raise TimeoutError("simulated FX model failure")
            return {"status":"ok", "asset":asset, "name":asset,"quote":ROW,
                    "headlines":[NEWS], "keywords":["기관 매수로 상승"],
                    "lines":["지수는 기관 매수로 상승했다."], "source_ids":[1]}
        statuses = kr.run(now=NOW, quotes=lambda _:dict.fromkeys(kr.ASSETS, ROW),
                          read=read, collect=Mock(), analyze=analyze, upload=upload,
                          sleeper=lambda _:None, clock=lambda:NOW)
        self.assertEqual(statuses, {"kospi":"ok","kosdaq":"ok","usdkrw":"error"})
        self.assertEqual(snapshots, [["kospi", "kosdaq"]])
