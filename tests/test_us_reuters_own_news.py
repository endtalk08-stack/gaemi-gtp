import unittest

from backend.us_reuters_own_news import category


class ReutersUsOnlyTest(unittest.TestCase):
    def test_foreign_market_news_is_dropped_before_any_request(self):
        for title in [
            "India's Nifty falls as oil prices rise",
            "Japan's core CPI rises 2.5%",
            "Indian bonds rise as Fed cut bets grow",
            "South African rand slips against dollar",
            "CANADA FX DEBT - Canadian dollar strengthens, benchmark yield slips",
            "Moody's lowers Finland's outlook to 'negative' on rising debt, fiscal risks",
            "Oil prices rise on supply fears",
        ]:
            self.assertIsNone(category(title), title)

    def test_us_market_news_is_kept(self):
        self.assertEqual(category("Gold falls as Fed rate hike bets rise"), "원자재")
        self.assertEqual(category("US jobless claims fall to 210,000"), "지표")
        self.assertEqual(category("Wall St ends higher as Treasury yields ease"), "지수")
        self.assertEqual(category("Fed's Cook says central bank has more rate hikes ahead of it"), "금리")
        self.assertEqual(category("Dollar heads for eighth weekly gain versus euro on rate outlook"), "국제")
        self.assertEqual(category("US-China trade talks resume in Geneva"), "정책")


if __name__ == "__main__":
    unittest.main()
