import datetime as dt
import unittest

from backend import us_corp_calendar as corp

NOW = dt.datetime(2026, 11, 30, 0, 0, tzinfo=dt.timezone.utc)
START, END = int((NOW - dt.timedelta(days=29)).timestamp()), int((NOW + dt.timedelta(days=10)).timestamp())
EX = int((NOW + dt.timedelta(days=1)).timestamp())
PAY = int((NOW + dt.timedelta(days=30)).timestamp())


def dividends():
    return [{"symbol": "NYSE:LMT", "type": "stock", "description": "Lockheed Martin", "dividend_ex_date_upcoming": EX,
             "dividend_amount_upcoming": 3.6, "dividend_amount_recent": 3.45, "dividend_payment_date_upcoming": PAY,
             "dividends_yield": 2.38},
            {"symbol": "NYSE:KO", "type": "stock", "description": "Coca-Cola", "dividend_ex_date_upcoming": EX,
             "dividend_amount_upcoming": 0.53, "dividend_amount_recent": 0.53},
            {"symbol": "AMEX:IINC", "type": "fund", "dividend_ex_date_upcoming": EX, "dividend_amount_upcoming": 0.2}]


def ipos(price=16):
    return [{"symbol": "NASDAQ:BBTX", "description": "Bambusa Therapeutics, Inc.", "ipo_offer_time": int((NOW - dt.timedelta(hours=10)).timestamp()),
             "ipo_offer_price_usd": price, "ipo_price_range_usd": "15.00 - 17.00", "ipo_deal_amount_usd": 168888880,
             "ipo_market_cap_usd": 815078880}]


class CorpTest(unittest.TestCase):
    def test_rows_and_news(self):
        rows = corp.build_dividends(dividends(), START, END)
        self.assertEqual([r["ticker"] for r in rows], ["LMT", "KO"])          # fund and unknown tickers dropped
        self.assertEqual((rows[0]["actual"], rows[0]["previous"]), ("3.60", "3.45"))
        news = corp.dividend_news(rows[0])
        self.assertEqual(news["title"], "록히드 마틴은 주당 배당금을 3.45달러에서 3.60달러로 4.3% 올렸다. 배당락일은 12월 1일, 지급일은 12월 30일이다. 배당수익률은 2.38%다.")
        self.assertEqual(news["summary"], "")
        self.assertEqual(news["issues"], ["배당금 인상"])
        self.assertIsNone(corp.dividend_news(rows[1]))                       # unchanged dividend
        ipo = corp.build_ipos(ipos(), START, END)[0]
        self.assertEqual((ipo["actual"], ipo["forecast"]), ("16", "15-17"))
        n = corp.ipo_news(ipo)
        self.assertEqual(n["title"], "Bambusa Therapeutics, Inc.(BBTX)가 11월 29일 나스닥에 상장했다. 공모가는 16달러로 희망 범위(15~17달러) 안에서 정해졌다. 공모 규모는 1.7억 달러, 상장 시가총액은 8.2억 달러다.")
        self.assertEqual(n["summary"], "")
        self.assertEqual(n["issues"], ["IPO"])

    def test_first_run_only_remembers_then_new_ones_become_news(self):
        state = {}
        rows, news, used = corp.update(state, NOW, START, END, dividend_fetcher=dividends, ipo_fetcher=ipos,
                                       dividends_on=True)
        self.assertEqual((len(rows), news, used), (3, [], 2))
        self.assertEqual(corp.update(state, NOW + dt.timedelta(hours=1), START, END,
                                     dividend_fetcher=dividends, ipo_fetcher=ipos, dividends_on=True)[2], 0)     # not due
        later = NOW + dt.timedelta(hours=7)
        more = dividends() + [{"symbol": "NYSE:MCD", "type": "stock", "description": "McDonald's",
                               "dividend_ex_date_upcoming": EX, "dividend_amount_upcoming": 1.93, "dividend_amount_recent": 1.86}]
        _, news, _ = corp.update(state, later, START, END, dividend_fetcher=lambda: more, ipo_fetcher=ipos,
                                 dividends_on=True)
        self.assertEqual([n["keyword"] for n in news], ["배당금 인상"])

    def test_dividends_off_makes_no_request_no_row_no_news(self):
        self.assertFalse(corp.DIVIDEND_ON)
        calls = []
        state = {"corp_seen": []}
        rows, news, used = corp.update(state, NOW, START, END, dividend_fetcher=lambda: calls.append(1) or dividends(),
                                       ipo_fetcher=ipos)
        self.assertEqual(calls, [])
        self.assertEqual([r["kind"] for r in rows], ["ipo"])
        self.assertEqual(([n["keyword"] for n in news], used), (["IPO"], 1))   # IPO stays on


if __name__ == "__main__":
    unittest.main()
