import datetime as dt
import io
import json
import unittest

import backend.us_analyst_news as job

NOW = dt.datetime(2026, 11, 28, 18, 0, tzinfo=dt.timezone.utc)


def item(title, symbol, hours_ago=1, provider="tradingview", id_=None):
    return {"id": id_ or title, "title": title, "provider": {"id": provider},
            "published": (NOW - dt.timedelta(hours=hours_ago)).timestamp(), "relatedSymbols": [{"symbol": symbol}]}


class AnalystTest(unittest.TestCase):
    def test_broker_action_and_consensus_sentences(self):
        r = job.build(item("B. Riley Securities, Zscaler 투자의견 ‘매수’→‘중립’ 하향…목표주가 260달러→245달러 하향", "NASDAQ:ZS"))
        self.assertEqual(r["title"], "지스케일러, B. Riley Securities 목표주가 245달러로 내렸어요 (260달러→245달러). 투자의견은 매수→중립 하향이에요")
        self.assertEqual((r["category"], r["tickers"], r["keyword"]), ("투자의견", ["ZS"], "투자의견 하향"))
        r = job.build(item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ"))
        self.assertEqual(r["title"], "HP, Citigroup 목표주가 29달러로 올렸어요 (25달러→29달러). 투자의견은 중립 유지예요")
        self.assertEqual(r["keyword"], "목표가 상향")
        r = job.build(item("Cisco 12개월 목표주가 95.5달러로 상향, 상승 여력 12%", "NASDAQ:CSCO"))
        self.assertEqual(r["title"], "시스코 평균 목표주가가 95.5달러로 올라갔어요. 상승 여력은 12%예요")
        self.assertIn("FactSet", r["summary"])

    def test_skips_small_caps_and_other_providers(self):
        self.assertIsNone(job.build(item("AXT Inc 12개월 목표주가 82.77달러로 하향, 상승 여력 128%", "NASDAQ:AXTI")))
        self.assertIsNone(job.build(item("Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향", "NYSE:RDDT", provider="reuters")))

    def test_first_run_takes_only_recent_and_never_repeats(self):
        state = {}
        rows = job.new_items([item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ", 1),
                              item("Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향", "NYSE:RDDT", 30)], state, NOW, country_lookup=lambda symbol: "US")
        self.assertEqual([r["tickers"] for r in rows], [["HPQ"]])
        again = job.new_items([item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ", 1),
                               item("Morgan Stanley, Abercrombie & Fitch 투자의견 ‘중립’ 유지…목표주가 150달러→165달러 상향", "NYSE:ANF", 30)], state, NOW, country_lookup=lambda symbol: "US")
        self.assertEqual([r["tickers"] for r in again], [["ANF"]])       # after the first run, older new items count

    def test_us_issuer_filter_preserves_existing_consensus_list(self):
        items = [
            item("TSMC 12개월 목표주가 200달러로 상향, 상승 여력 12%", "NYSE:TSM"),
            item("Needham, Alibaba 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향", "NYSE:BABA"),
            item("Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향", "NYSE:RDDT"),
            item("Cisco 12개월 목표주가 95.5달러로 상향, 상승 여력 12%", "NASDAQ:CSCO"),
            item("AXT Inc 12개월 목표주가 82.77달러로 하향, 상승 여력 128%", "NASDAQ:AXTI"),
        ]
        countries = {"NYSE:TSM": "TW", "NYSE:BABA": "CN", "NYSE:RDDT": "US", "NASDAQ:CSCO": "US"}
        state = {}
        calls = []
        def lookup(symbol):
            calls.append(symbol)
            return countries[symbol]
        self.assertEqual(job.new_items(items, state, NOW, country_lookup=lookup), [])
        self.assertEqual(calls, ["NYSE:TSM", "NYSE:BABA"])
        rows = job.new_items(items, state, NOW, country_lookup=lookup)
        self.assertEqual([r["tickers"] for r in rows], [["RDDT"], ["CSCO"]])
        self.assertEqual(state["requests"], 4)
        self.assertEqual(job.new_items(items, state, NOW, country_lookup=lookup), [])
        self.assertEqual(len(calls), 4)

    def test_unknown_country_is_retried_and_cached(self):
        r = item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ")
        state = {}
        self.assertEqual(job.new_items([r], state, NOW, country_lookup=lambda s: None), [])
        self.assertNotIn(r["id"], state["analyst_seen"])
        self.assertEqual(len(job.new_items([r], state, NOW, country_lookup=lambda s: "US")), 1)
        r2 = dict(r, id="new-id")
        def must_not_call(symbol):
            self.fail("country should be cached")
        self.assertEqual(len(job.new_items([r2], state, NOW, country_lookup=must_not_call)), 1)

    def test_company_country_never_uses_listing_country(self):
        def opener(request, timeout):
            self.assertTrue(request.full_url.endswith("/NASDAQ:ARM/company"))
            return io.BytesIO(json.dumps({"success": True, "data": {
                "symbol": "NASDAQ:ARM", "company": {"country_code": "US", "country_code_fund": "GB"}
            }}).encode())
        self.assertEqual(job.company_country("NASDAQ:ARM", api_key="test", opener=opener), "GB")
        def missing(request, timeout):
            return io.BytesIO(json.dumps({"success": True, "data": {
                "symbol": "NASDAQ:ARM", "company": {"country_code": "US"}
            }}).encode())
        self.assertIsNone(job.company_country("NASDAQ:ARM", api_key="test", opener=missing))

    def test_lookup_budget_reserves_calls_for_other_jobs(self):
        r = item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ")
        state = {"requests": job.COUNTRY_REQUEST_CEILING}
        def must_not_call(symbol):
            self.fail("reserved budget should not be used")
        self.assertEqual(job.new_items([r], state, NOW, country_lookup=must_not_call), [])
        self.assertNotIn(r["id"], state["analyst_seen"])


if __name__ == "__main__":
    unittest.main()
