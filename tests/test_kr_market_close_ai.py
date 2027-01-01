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
            self.assertEqual(kr.run(now=day, quotes=quote, upload=upload, analyze=analyze), {})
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
        result = kr.run(now=NOW, quotes=lambda _: dict.fromkeys(kr.ASSETS, {**ROW, "at": STAMP - 86400}),
                        collect=collect, analyze=analyze, upload=upload)
        self.assertEqual(result, dict.fromkeys(kr.ASSETS, "no_current_close"))
        for fn in (collect, analyze, upload):
            fn.assert_not_called()
        for moment in (NOW.replace(hour=14), NOW - dt.timedelta(days=1)):
            quote = Mock()
            self.assertEqual(kr.run(now=moment, quotes=quote), {})
            quote.assert_not_called()

    def test_uses_only_today_and_reuses_no_reason_validation(self):
        upload, collect, sleep, ai = Mock(), Mock(), Mock(), Mock(return_value=(
            {"keywords": [], "lines": [], "source_ids": []}, 7))
        yesterday = {**NEWS, "published_at": (NOW - dt.timedelta(days=1)).isoformat()}
        def analyze(asset, *, now, quotes, fetch):
            return us.analyze(asset, now=now, quotes=quotes, fetch=fetch, reader=lambda *a, **kw: [], groq=ai)
        status = kr.run(now=NOW, quotes=lambda _: dict.fromkeys(kr.ASSETS, ROW),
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
        statuses = kr.run(now=NOW, quotes=lambda _: {"kospi": ROW}, collect=Mock(), analyze=analyze,
                          read=lambda _: [NEWS], upload=upload, clock=lambda: NOW)
        self.assertEqual(statuses, {"kospi": "ok", "kosdaq": "no_current_close"})
        payload, key = upload.call_args.args
        self.assertNotEqual(key, us.MARKET_KEY)
        self.assertEqual([row["asset"] for row in payload["items"]], ["kospi"])
        self.assertEqual(payload["items"][0]["article_format"], "market_free_summary")
        self.assertNotIn("kospi", us.DEFAULT_ASSETS)
        self.assertNotIn("kosdaq", us.DEFAULT_ASSETS)
