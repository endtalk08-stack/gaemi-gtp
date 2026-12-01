import datetime as dt
import unittest

import backend.us_analyst_news as job

NOW = dt.datetime(2026, 11, 28, 18, 0, tzinfo=dt.timezone.utc)

CURRENT_ANALYST_TICKERS = (
    "ABNB",
    "ACN",
    "ADAM",
    "AEE",
    "AFYA",
    "AHR",
    "AKR",
    "ALB",
    "ALL",
    "AMTM",
    "AORT",
    "APA",
    "ARR",
    "ASH",
    "ASO",
    "ATNM",
    "AVA",
    "AZO",
    "BANC",
    "BBOT",
    "BF.A",
    "BIRK",
    "BOKF",
    "BRX",
    "CADL",
    "CALC",
    "CAPR",
    "CASY",
    "CBIO",
    "CHH",
    "CHMI",
    "CNM",
    "COGT",
    "COLB",
    "COMP",
    "COST",
    "CPA",
    "CPT",
    "CQP",
    "CRM",
    "CROX",
    "CUBE",
    "DBI",
    "DC",
    "DE",
    "DEI",
    "DG",
    "DOC",
    "DPZ",
    "DRH",
    "DXCM",
    "DYN",
    "EGP",
    "EVRG",
    "EW",
    "EXE",
    "EXR",
    "FCNCA",
    "FHB",
    "FHN",
    "FRBT",
    "FUN",
    "GH",
    "GOSS",
    "GPC",
    "GPK",
    "GPOR",
    "GRRR",
    "H",
    "HD",
    "HGV",
    "HIMS",
    "HLT",
    "HMR",
    "HPP",
    "HST",
    "HYMC",
    "IBP",
    "IDYA",
    "INTU",
    "IP",
    "IREN",
    "IVT",
    "JAN",
    "KIM",
    "KNTK",
    "KR",
    "KRG",
    "KSS",
    "KTOS",
    "LINC",
    "LIND",
    "LLY",
    "LNG",
    "LULU",
    "MAA",
    "MAR",
    "MCHP",
    "MLTX",
    "MRVL",
    "NEO",
    "NNE",
    "NU",
    "OHI",
    "OKLO",
    "OMC",
    "ONB",
    "OPTU",
    "PAGS",
    "PAYX",
    "PD",
    "PEB",
    "PGR",
    "PK",
    "PKG",
    "PNFP",
    "PPTA",
    "PRKS",
    "RBRK",
    "RDDT",
    "REG",
    "RHP",
    "RLJ",
    "SBRA",
    "SBUX",
    "SHO",
    "SLGN",
    "SM",
    "SMMT",
    "SNAP",
    "SNDK",
    "SNOW",
    "SO",
    "SPOT",
    "SSB",
    "STDN",
    "STNE",
    "SW",
    "SYK",
    "TEM",
    "TLSA",
    "TRGP",
    "TTWO",
    "ULTA",
    "UMBF",
    "USAR",
    "VAC",
    "VG",
    "VICR",
    "VTEX",
    "VTR",
    "W",
    "WAL",
    "WEC",
    "WELL",
    "WH",
    "WSM",
    "XIFR",
    "XYZ",
    "Z",
    "ZBH",
    "ZGN",
    "ZIM",
    "ZIONP",
    "ZS",
)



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
                              item("Needham, Reddit 투자의견 ‘매수’ 유지…목표주가 150달러→110달러 하향", "NYSE:RDDT", 30)], state, NOW)
        self.assertEqual([r["tickers"] for r in rows], [["HPQ"]])
        again = job.new_items([item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ", 1),
                               item("Morgan Stanley, Abercrombie & Fitch 투자의견 ‘중립’ 유지…목표주가 150달러→165달러 상향", "NYSE:ANF", 30)], state, NOW)
        self.assertEqual([r["tickers"] for r in again], [["ANF"]])       # after the first run, older new items count


    def test_analyst_only_korean_company_names(self):
        cases = {
            "EGP": ("EastGroup Properties", "이스트그룹 프로퍼티스"),
            "DYN": ("Dyne Therapeutics", "다인 테라퓨틱스"),
            "USAR": ("USA Rare Earth", "USA 레어어스"),
            "COMP": ("Compass", "컴패스"),
            "DG": ("Dollar General", "달러 제너럴"),
            "IREN": ("IREN", "아이렌"),
            "HMR": ("Heidmar Maritime Holdings", "하이드마 마리타임"),
            "GRRR": ("Gorilla Technology", "고릴라 테크놀로지"),
            "ZION": ("Zions Bancorp", "자이언스 뱅코프"),
        }
        for ticker, (english, korean) in cases.items():
            with self.subTest(ticker=ticker):
                row = job.build(item(
                    "Morgan Stanley, %s 투자의견 ‘매수’ 유지" % english,
                    "NYSE:" + ticker,
                ))
                self.assertIsNotNone(row)
                self.assertTrue(row["title"].startswith(korean + ", "), row["title"])
                self.assertEqual(row["tickers"], [ticker])

    def test_analyst_name_fallback_preserves_existing_and_unknown_names(self):
        known = job.build(item(
            "B. Riley Securities, Zscaler 투자의견 ‘매수’ 유지", "NASDAQ:ZS"))
        self.assertTrue(known["title"].startswith("지스케일러, "))
        unknown = job.build(item(
            "Morgan Stanley, Example Systems 투자의견 ‘매수’ 유지", "NYSE:ZZZZ"))
        self.assertTrue(unknown["title"].startswith("Example Systems, "))


    def test_all_current_analyst_tickers_resolve_to_korean_names(self):
        for ticker in CURRENT_ANALYST_TICKERS:
            with self.subTest(ticker=ticker):
                row = job.build(item(
                    "Morgan Stanley, Example Company 투자의견 ‘매수’ 유지",
                    "NYSE:" + ticker,
                ))
                self.assertIsNotNone(row)
                company_name = row["title"].split(", ", 1)[0]
                self.assertNotEqual(company_name, "Example Company")
                self.assertRegex(company_name, r"[가-힣]")


if __name__ == "__main__":
    unittest.main()
