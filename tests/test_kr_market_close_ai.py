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

    def test_uses_only_today_and_one_call(self):
        upload, collect, ai = Mock(), Mock(), Mock(return_value=(
            {"keywords": [], "lines": [], "source_ids": []}, 7))
        yesterday = {**NEWS, "published_at": (NOW - dt.timedelta(days=1)).isoformat()}
        news = {**NEWS, "description": "외국인 매수로 양 시장이 상승했다. " * 10}
        def analyze(**kwargs):
            return kr.analyze_close(**kwargs, reader=lambda *a, **kw: [], groq=ai)
        status = kr.run(now=NOW, quotes=lambda _: dict.fromkeys(kr.ASSETS, ROW),
                        collect=collect, analyze=analyze, read=lambda _: [yesterday, news],
                        upload=upload, clock=lambda: NOW)
        self.assertEqual(status, {"krclose": "no_reason"})
        ai.assert_called_once()
        self.assertNotIn("[2]", ai.call_args.args[0])
        self.assertEqual(upload.call_args.args[1], kr.MARKET_KEY)
        self.assertEqual(upload.call_args.args[0]["items"], [])

    def test_combined_mixed_close_published_once_with_four_lines(self):
        upload = Mock()
        news = {**NEWS, "description": "기관 매수로 코스피 상승, 코스닥 하락했다. " * 10}
        lines = ["코스피가 상승했다.", "매수가 이어졌다.", "코스닥은 하락했다.", "매도가 이어졌다."]
        ai = Mock(return_value=({"keywords": ["기관 매수와 매도로 혼조"], "lines": lines, "source_ids": [1]}, 7))
        def analyze(**kwargs):
            return kr.analyze_close(**kwargs, reader=lambda *a, **kw: [], groq=ai)
        status = kr.run(now=NOW, quotes=lambda _: {"kospi": ROW, "kosdaq": {**ROW, "change_pct": -1}},
                        collect=Mock(), analyze=analyze, read=lambda _: [news],
                        upload=upload, clock=lambda: NOW)
        self.assertEqual(status, {"krclose": "ok"})
        ai.assert_called_once()
        self.assertIn("코스피 상승, 코스닥 하락", ai.call_args.args[0])
        payload, key = upload.call_args.args
        self.assertEqual(key, kr.MARKET_KEY)
        self.assertEqual(len(payload["items"]), 1)
        item = payload["items"][0]
        self.assertEqual(item["asset"], "krclose")
        self.assertEqual(item["related_assets"], list(kr.ASSETS))
        self.assertEqual(item["lines"], lines)
        self.assertEqual(item["article_format"], "market_free_summary")

    def test_missing_index_does_not_publish_partial_close(self):
        upload, analyze = Mock(), Mock()
        status = kr.run(now=NOW, quotes=lambda _: {"kospi": ROW}, collect=Mock(), analyze=analyze,
                        upload=upload, clock=lambda: NOW)
        self.assertEqual(status, {"kospi": "ready", "kosdaq": "no_current_close"})
        upload.assert_not_called()
        analyze.assert_not_called()
        self.assertNotIn("kospi", us.DEFAULT_ASSETS)
        self.assertNotIn("kosdaq", us.DEFAULT_ASSETS)
