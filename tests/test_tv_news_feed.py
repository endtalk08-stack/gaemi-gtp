import datetime as dt
import unittest

from backend import tv_news_feed as feed

NOW = dt.datetime(2026, 11, 30, 12, 0, tzinfo=dt.timezone.utc)
RECENT = (NOW - dt.timedelta(hours=1)).isoformat()


def row(**kw):
    base = {"id": "x", "provider": "Reuters", "title_ko": "", "title_en": "", "categories": ["stock"],
            "symbols": [], "published": RECENT, "story_path": "/news/x/"}
    base.update(kw)
    return base


class FeedTest(unittest.TestCase):
    def test_labels(self):
        nvda = feed.item_of(row(id="a", title_en="Nvidia raises price target", title_tr="엔비디아 목표가 상향",
                                symbols=["NASDAQ:NVDA", "TVC:US10Y"]))
        self.assertEqual((nvda["category"], nvda["tickers"], nvda["title"]), ("투자의견", ["NVDA"], "엔비디아 목표가 상향"))
        self.assertIn("미 국채", nvda["markets"])
        self.assertEqual(nvda["url"], "https://www.tradingview.com/news/x/")
        ko = feed.item_of(row(id="b", provider="Hankyung", title_ko="반도체 호황에 기업 실적 개선", categories=["economic"]))
        self.assertEqual(ko["category"], "시장")
        self.assertIn("#반도체", ko["issues"])
        self.assertEqual(ko["url"], "https://kr.tradingview.com/news/x/")
        coin = feed.item_of(row(id="c", title_ko="비트코인 8만 달러 붕괴", categories=["crypto"], symbols=["BITSTAMP:BTCUSD"]))
        self.assertEqual((coin["category"], coin["markets"]), ("ETF", ["비트코인"]))
        oil = feed.item_of(row(id="d", title_ko="유가 3주 연속 하락", categories=["futures"], symbols=["NYMEX:CL1!"]))
        self.assertEqual((oil["category"], oil["markets"]), ("원자재", ["WTI 유가"]))
        both = feed.item_of(row(id="g", title_ko="공급 우려로 3주 연속 하락세 끝낼 유가", categories=["stock", "futures"]))
        self.assertEqual(both["category"], "원자재")
        ceo = feed.item_of(row(id="h", title_ko="온도파이낸스 CEO \"토큰화가 금융 바꿀 것\"", categories=["stock"]))
        self.assertEqual(ceo["category"], "종목")
        self.assertIsNone(feed.item_of(row(id="e", title_en="Not translated yet")))   # English waits for translation
        self.assertIsNone(feed.item_of(row(id="f", title_ko="링크 없음", story_path="")))

    def test_translation_budget_newest_first(self):
        rows = [row(id=str(i), title_en="x" * 100, published=(NOW - dt.timedelta(minutes=i)).isoformat()) for i in range(5)]
        rows.append(row(id="old", title_en="y" * 10, published=(NOW - dt.timedelta(hours=7)).isoformat()))
        state = {}
        sent = []
        feed.DAILY_CHARS, saved = 250, feed.DAILY_CHARS
        try:
            n = feed.translate_new(rows, state, NOW, lambda texts: (sent.append(texts) or ["번역"] * len(texts), "deepl"))
        finally:
            feed.DAILY_CHARS = saved
        self.assertEqual(n, 2)
        self.assertEqual([r["id"] for r in rows if r.get("title_tr")], ["0", "1"])
        self.assertEqual(state["tr_chars"], 200)


if __name__ == "__main__":
    unittest.main()
