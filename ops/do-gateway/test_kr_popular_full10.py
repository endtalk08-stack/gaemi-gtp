import datetime as dt
import unittest
from unittest.mock import Mock
from kr_popular_full10_test import KST, run

NOW = dt.datetime(2026, 12, 21, 12, 40, tzinfo=KST)
def board():
    return {"ok": True, "market": "kr", "rank_as_of": NOW.isoformat(), "items": [
        {"rank": i, "name": "검증기업"+str(i), "change_pct": 1.5} for i in range(1, 11)]}
def article(stock, mark):
    return [{"title": stock["name"]+" 관련 보도", "published_at": mark.isoformat(), "url":"https://example.test/a"}]

class FullTen(unittest.TestCase):
    def test_all_ten_same_direction_and_nine_spacing_gaps(self):
        ai = Mock(return_value=({"kind":"skip"}, {"model":"openai/gpt-oss-120b"}))
        wait, save = Mock(), Mock()
        res = run(board(),NOW,article,ai,wait=wait,tick=lambda:0,clock=lambda:NOW,save=save)
        self.assertEqual(res["model_calls"],10)
        self.assertEqual([call.args[0]["rank"] for call in ai.call_args_list],list(range(1,11)))
        self.assertEqual([call.args[0] for call in wait.call_args_list],[300]*9)
        self.assertTrue(res["completed"]); self.assertEqual(save.call_count,21)
        self.assertTrue(all(item["status"]=="model_skip" for item in res["rows"]))
    def test_missing_news_skips_but_all_rows_report(self):
        ai=Mock(return_value=({"kind":"skip"}, {}))
        res=run(board(),NOW,lambda s,m: article(s,m) if s["rank"]%2 else [],ai,wait=Mock(),clock=lambda:NOW)
        self.assertEqual(res["model_calls"],5)
        self.assertEqual([r["rank"] for r in res["rows"] if r["status"]=="no_collected_news"],[2,4,6,8,10])
    def test_provider_limit_does_not_retry(self):
        ai=Mock(side_effect=RuntimeError("groq_http_429"))
        res=run(board(),NOW,article,ai,wait=Mock(),clock=lambda:NOW)
        ai.assert_called_once()
        self.assertEqual(res["stopped"],"groq_http_429")
        self.assertEqual(res["rows"][9]["status"],"not_called_after_provider_stop")

