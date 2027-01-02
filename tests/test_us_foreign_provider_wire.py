import datetime as dt
import unittest
from unittest.mock import patch, Mock, mock_open

from backend import us_foreign_provider_wire as wire

NOW=dt.datetime(2027,1,2,12,tzinfo=dt.timezone.utc)

def row(provider="coinness", ident="1", title="비트코인 ETF 순유출", minutes=10, **more):
    return {"provider":{"id":provider},"id":ident,"title":title,"published":(NOW-dt.timedelta(minutes=minutes)).timestamp(),
            "storyPath":"/news/"+provider+"_"+ident+":0/",**more}

class ForeignWireTest(unittest.TestCase):
    def test_single_list(self):
        getter=Mock(return_value={"items":[row()]})
        self.assertEqual(wire.fetch_list(getter),[row()])
        getter.assert_called_once_with("",{"provider":"globenewswire,coinness,tokenpost","lang":"ko","paginate":"true","limit":200})

    def test_scope_and_time_and_dedup(self):
        rows=[row(),row(),row("tokenpost"),row("globenewswire"),
              row("hankyung"),row("bloomingbit"),row(minutes=1441),row(minutes=-6),
              row(ident="missing",storyPath=""),row(ident="unsafe",storyPath="//attacker.example/news/")]
        selected=wire.select(rows,NOW)
        self.assertEqual(len(selected),3)
        self.assertEqual({r["provider_id"] for r in selected},set(wire.PROVIDERS))
        self.assertTrue(all(r["source_published_at"]==r["published_at"] for r in selected))
        self.assertTrue(all(r["title"]=="비트코인 ETF 순유출" and not r["keyword"] and not r["issues"] for r in selected))
        self.assertTrue(all("body" not in r and "summary" not in r for r in selected))
        self.assertTrue(all("비트코인" in r["markets"] for r in selected))

    def test_unknown_is_published_and_no_tags_guessed(self):
        with patch.object(wire,"source_category",return_value=None),patch.object(wire,"direct_tickers",return_value=[]):
            selected=wire.select([row(title="완전히 새로운 사건",relatedSymbols=[{"symbol":"BINANCE:BTCUSDT"}])],NOW)
        self.assertEqual(selected[0]["category"],"미분류")
        self.assertEqual(selected[0]["markets"],[])
        self.assertEqual(selected[0]["main_category"],"외신")
        self.assertEqual(selected[0]["tickers"],[])

    def test_source_url_preferred(self):
        selected=wire.select([row(sourceUrl="https://coinness.com/news/123")],NOW)
        self.assertEqual(selected[0]["source_url"],"https://coinness.com/news/123")

    def test_cadence_expiry_and_preserve(self):
        state={"items":[],"attempts":{},"dirty":False}
        def read(_):return state
        def write(value,_):state.update(value)
        fetch=Mock(side_effect=[[row()], [row("tokenpost")], []])
        upload=Mock()
        with patch.object(wire,"read_state",side_effect=read),patch.object(wire,"write_state",side_effect=write),patch("builtins.open",mock_open()),patch.object(wire.fcntl,"flock"):
            self.assertEqual(wire.run(NOW,list_fetcher=fetch,uploader=upload)["new"],1)
            self.assertEqual(wire.run(NOW+dt.timedelta(minutes=4),list_fetcher=fetch,uploader=upload)["status"],"not_due")
            self.assertEqual(wire.run(NOW+dt.timedelta(minutes=5),list_fetcher=fetch,uploader=upload)["count"],2)
            self.assertEqual(wire.run(NOW+dt.timedelta(hours=24),list_fetcher=fetch,uploader=upload)["count"],0)
        self.assertEqual(fetch.call_count,3)
        self.assertEqual(upload.call_count,3)

if __name__=="__main__":
    unittest.main()
