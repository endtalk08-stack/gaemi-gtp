"""Analyst fixed scope and Alpaca turnover-based scope are independent."""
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

class TurnoverAlpacaScope(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from backend import us_alpaca_private as job
        self.names={"NVDA":"엔비디아","HPE":"HP엔터프라이즈","IREN":"아이렌","BRKB":"버크셔","GOOGL":"알파벳"}
        self.names.update({f"MOCK{i}":f"종목{i}" for i in range(94)})
        self.symbols=tuple("BRK.B" if s=="BRKB" else s for s in self.names)+("GOOG",)
        self.addCleanup(patch.stopall)
        patch.object(job,"turnover_scope",return_value=(self.names,self.symbols)).start()

    def test_receive_and_pending_gate_before_ai(self):
        from collections import Counter
        from unittest.mock import patch
        from backend import us_alpaca_private as job
        db = job.connect_db(":memory:")
        stats = Counter()
        now = dt.datetime.now(dt.timezone.utc)
        def row(ident, symbol):
            return {"id":ident,"headline":"New product "+ident,"symbols":[symbol],
                    "created_at":now.isoformat(),"summary":"Example", "url":"https://example.com/"+ident}
        self.assertEqual(set(job.ranking()),set(self.names))
        self.assertEqual(len(self.symbols),100)
        job.accept(db,row("a","XYZ"),job.ranking(),now.timestamp(),stats)
        self.assertEqual(stats["outside_scope"],1)
        job.accept(db,row("old","XYZ"),{"XYZ":"기타"},now.timestamp(),stats)
        with patch.object(job.urllib.request,"urlopen",side_effect=AssertionError("no AI calls")):
            job.process(db,"fixture",stats)
        self.assertEqual(db.execute("SELECT status FROM news WHERE id='old'").fetchone()[0],"outside_scope")
        job.accept(db,row("stock","IREN"),job.ranking(),now.timestamp(),stats)
        job.accept(db,row("alias","BRK.B"),job.ranking(),now.timestamp(),stats)
        self.assertEqual(db.execute("SELECT ticker FROM news WHERE id='alias'").fetchone()[0],"BRKB")
        self.assertEqual(db.execute("SELECT ticker FROM news WHERE id='stock'").fetchone()[0],"IREN")
        db.close()

    def test_catchup_single_request_exact_turnover_scope(self):
        from collections import Counter
        from unittest.mock import patch
        from backend import us_alpaca_private as job
        db=job.connect_db(":memory:")
        requests=[]
        def opener(request,timeout):
            requests.append(request)
            return io.BytesIO(b'{"news":[]}')
        with patch.object(job.urllib.request,"urlopen",side_effect=opener):
            job.catchup(db,job.ranking(),"key","secret",Counter())
        self.assertEqual(len(requests),1)
        query=urllib.parse.parse_qs(urllib.parse.urlsplit(requests[0].full_url).query)
        self.assertEqual(tuple(query["symbols"][0].split(",")),self.symbols)
        db.close()

    def test_stream_subscribes_to_exact_100_turnover_symbols(self):
        import asyncio
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import patch
        from backend import us_alpaca_private as job
        async def run(path):
            stop=asyncio.Event()
            sent=[]
            symbols=self.symbols
            class Socket:
                async def __aenter__(self): return self
                async def __aexit__(self,*args): pass
                async def send(self,msg): sent.append(json.loads(msg))
                async def recv(self):
                    if not sent: return json.dumps([{"T":"success","msg":"connected"}])
                    if len(sent)==1: return json.dumps([{"T":"success","msg":"authenticated"}])
                    stop.set()
                    return json.dumps([{"T":"subscription","news":list(symbols)}])
            provider=SimpleNamespace(connect=lambda *a,**k:Socket())
            with patch.dict("sys.modules",{"websockets":provider}), patch.object(job,"recovery"):
                await job.stream_forever(path,"key","secret",stop)
            self.assertEqual(sent[-1],{"action":"subscribe","news":list(symbols)})
        with tempfile.TemporaryDirectory() as temp:
            asyncio.run(run(Path(temp)/"pilot.sqlite3"))

    def test_active_feed_hides_outside_but_preserves_db(self):
        import tempfile
        from collections import Counter
        from backend import us_alpaca_private as job
        from backend import us_alpaca_public_export as export
        now=dt.datetime.now(dt.timezone.utc)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"pilot.sqlite3"
            with job.connect_db(path) as db:
                for symbol in ("NVDA","HPE"):
                    job.accept(db,{"id":symbol,"headline":"Company "+symbol,"symbols":[symbol],
                               "created_at":now.isoformat(),"summary":"Example",
                               "url":"https://example.com/"+symbol},{symbol:symbol},now.timestamp(),Counter())
                result={"publish":True,"title":"기업 소식","lines":["새 소식이다.","내용이다."],"keyword":"새 소식","category":"제품"}
                db.execute("UPDATE news SET status='private_ready',result=?",(json.dumps(result),))
                db.commit()
            rows=export.build_feed(path,now)["items"]
            self.assertEqual([row["tickers"] for row in rows],[["NVDA"]])
            # New articles accepted through a complete turnover scope are exported even if
            # the ticker wasn't in the original fixed heatmap list.
            with job.connect_db(path) as db:
                job.accept(db,{"id":"new-HPE","headline":"New HPE contract","symbols":["HPE"],
                    "created_at":now.isoformat(),"summary":"Example","url":"https://example.com/new-HPE"},
                    self.names,now.timestamp(),Counter(),turnover=True)
                db.execute("UPDATE news SET status='private_ready',result=? WHERE id='new-HPE'",(json.dumps(result),))
                db.commit()
            self.assertEqual({tuple(row["tickers"]) for row in export.build_feed(path,now)["items"]},{("NVDA",),("HPE",)})
            with job.connect_db(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM news").fetchone()[0],3)

if __name__ == "__main__":
    unittest.main()
