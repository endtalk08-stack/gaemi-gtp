"""Fixed scope shared by both independent news collectors."""
import datetime as dt
import io
import json
import unittest
import urllib.parse
from pathlib import Path
from backend import us_analyst_news as analyst
from backend import us_econ_calendar as calendar
from backend.us_stock_news_scope import (
    US_NEWS_SYMBOLS, ALPACA_NEWS_SYMBOLS, TRADINGVIEW_NEWS_SYMBOLS, canonical_news_symbol,
)

class FixedStockNewsScope(unittest.TestCase):
    def test_fixed_scope_matches_heatmap(self):
        # Source is the actual existing server's approved heatmap rows.
        import ast
        path = Path(__file__).resolve().parents[1] / "backend/kiwoom_us_top20_api.py"
        tree = ast.parse(path.read_text())
        roster = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "_FEATURED_INDUSTRY_STOCKS" for t in n.targets))
        self.assertEqual(US_NEWS_SYMBOLS, {s for group in roster.values() for s in group})
        self.assertEqual(len(US_NEWS_SYMBOLS), 52)
        self.assertEqual(len(ALPACA_NEWS_SYMBOLS), 52)
        self.assertEqual(len(TRADINGVIEW_NEWS_SYMBOLS), 52)
        self.assertEqual(calendar.analyst_top100_symbols(), US_NEWS_SYMBOLS)

    def test_tradingview_request_exactly_one_call_fixed_52(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            return io.BytesIO(b'{"data":{"items":[]}}')
        self.assertEqual(analyst.fetch(api_key="fixture", opener=opener), [])
        self.assertEqual(len(requests), 1)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(requests[0].full_url).query)
        self.assertEqual(query["lang"], ["ko"])
        self.assertEqual(query["market_country"], ["US"])
        self.assertEqual(tuple(query["symbol"][0].split(",")), TRADINGVIEW_NEWS_SYMBOLS)

    def test_opinion_filter_before_parser_and_prune_only_opinions(self):
        now = dt.datetime.now(dt.timezone.utc)
        state = {}
        raw = lambda ticker, ident: {"id": ident, "relatedSymbols":[{"symbol":ticker}]}
        from unittest.mock import patch
        row = {"published_at":now.isoformat(),"tickers":["NVDA"]}
        with patch.object(analyst, "build", return_value=row) as parser:
            self.assertEqual(analyst.new_items([raw("NASDAQ:NVDA","yes"), raw("NYSE:HPE","no")],
                          state, now, allowed_symbols=US_NEWS_SYMBOLS), [row])
            self.assertEqual(parser.call_count, 1)
            self.assertEqual(state["analyst_seen"], ["yes"])
        yes = {"category":"투자의견","tickers":["BRK.B"]}
        no = {"category":"투자의견","tickers":["HPE"]}
        unchanged = {"category":"실적","tickers":["HPE"]}
        state = {"news":[yes,no,unchanged]}
        writes = []
        self.assertEqual(calendar.prune_analyst_news(state, US_NEWS_SYMBOLS, now, lambda *a:writes.append(a)),1)
        self.assertEqual(state["news"],[yes,unchanged])
        self.assertEqual(len(writes),1)
        self.assertTrue(calendar.analyst_in_top100({"tickers":["GOOG"]},US_NEWS_SYMBOLS))
        self.assertFalse(calendar.analyst_in_top100({"tickers":["NVDA","HPE"]},US_NEWS_SYMBOLS))

if __name__ == "__main__":
    unittest.main()
