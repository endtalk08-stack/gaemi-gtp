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
        self.assertEqual(r["title"], "B. 라일리 증권사가 지스케일러의 목표주가를 260달러에서 245달러로 5.8% 내렸다. 투자의견을 매수에서 중립으로 낮췄다.")
        self.assertEqual(r["summary"], "")
        self.assertEqual((r["category"], r["tickers"], r["keyword"]), ("투자의견", ["ZS"], "투자의견 하향"))
        self.assertEqual(r["issues"], ["목표주가 5.8% 하향"])
        r = job.build(item("BTIG, Marvell Technology 투자의견 ‘매수’ 유지…목표주가 10달러→12달러 상향", "NASDAQ:MRVL"))
        self.assertEqual(r["title"], "비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸다. 투자의견 매수는 유지했다.")
        r = job.build(item("Needham, MongoDB 투자의견 ‘매수’ 유지…목표주가 300달러→250달러 하향", "NASDAQ:MDB"))
        self.assertEqual(r["title"], "니덤 증권사가 몽고DB의 목표주가를 300달러에서 250달러로 16.7% 내렸다. 투자의견 매수는 유지했다.")
        self.assertEqual(r["issues"], ["목표주가 16.7% 하향"])
        r = job.build(item("Citigroup, HP 투자의견 ‘중립’ 유지…목표주가 25달러→29달러 상향", "NYSE:HPQ"))
        self.assertEqual(r["title"], "씨티그룹 증권사가 HP의 목표주가를 25달러에서 29달러로 16% 올렸다. 투자의견 중립은 유지했다.")
        self.assertEqual(r["keyword"], "목표가 상향")
        self.assertEqual(r["issues"], ["목표주가 16% 상향"])
        r = job.build(item("Cisco 12개월 목표주가 95.5달러로 상향, 상승 여력 12%", "NASDAQ:CSCO"))
        self.assertEqual(r["title"], "시스코 애널리스트 평균 목표주가가 95.5달러로 올라갔다. 현재 주가보다 12% 높은 수준이다.")
        self.assertEqual(r["summary"], "")
        self.assertEqual(r["issues"], ["평균 목표주가 95.5달러 상향"])
        self.assertEqual(r["data_source"], "FactSet")

    def test_target_price_move_takes_priority_over_rating_change(self):
        r = job.build(item(
            "Bernstein, Micron Technology 투자의견 ‘시장수익률 상회’→‘시장수익률’ 하향…목표주가 1,300달러→760달러 하향",
            "NASDAQ:MU",
        ))
        self.assertEqual(r["issues"], ["목표주가 41.5% 하향"])
        # The separate keyword field is intentionally unchanged in this scoped fix.
        self.assertEqual(r["keyword"], "투자의견 하향")

    def test_rating_only_change_remains_the_related_issue(self):
        r = job.build(item(
            "Bernstein, Micron Technology 투자의견 ‘시장수익률 상회’→‘시장수익률’ 하향",
            "NASDAQ:MU",
        ))
        self.assertEqual(r["issues"], ["투자의견 시장수익률 하향"])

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
                self.assertTrue(row["title"].startswith("모건스탠리 증권사가 " + korean), row["title"])
                self.assertNotIn(english, row["title"])
                self.assertEqual(row["summary"], "")
                self.assertEqual(row["tickers"], [ticker])

    def test_analyst_name_fallback_preserves_existing_and_unknown_names(self):
        known = job.build(item(
            "B. Riley Securities, Zscaler 투자의견 ‘매수’ 유지", "NASDAQ:ZS"))
        self.assertTrue(known["title"].startswith("B. 라일리 증권사가 지스케일러"))
        unknown = job.build(item(
            "Morgan Stanley, Example Systems 투자의견 ‘매수’ 유지", "NYSE:ZZZZ"))
        self.assertIn("Example Systems", unknown["title"])
        self.assertTrue(unknown["title"].startswith("모건스탠리 증권사가 "))
        self.assertEqual(unknown["summary"], "")

    def test_all_current_analyst_tickers_resolve_to_korean_names(self):
        for ticker in CURRENT_ANALYST_TICKERS:
            with self.subTest(ticker=ticker):
                row = job.build(item(
                    "Morgan Stanley, Example Company 투자의견 ‘매수’ 유지",
                    "NYSE:" + ticker,
                ))
                self.assertIsNotNone(row)
                self.assertNotIn("Example Company", row["title"])
                self.assertRegex(row["title"], r"[가-힣]")
                self.assertEqual(row["summary"], "")


    def test_broker_display_names_and_body_credit(self):
        cases = {
            "Argus Research": "아거스 리서치",
            "B of A Securities": "뱅크오브아메리카 증권",
            "B. Riley Securities": "B. 라일리 증권",
            "BMO Capital": "BMO 캐피털",
            "BTIG": "비티아이지",
            "Barclays": "바클레이스",
            "CIBC": "씨아이비씨",
            "Chardan Capital": "차단 캐피털",
            "Citizens": "시티즌스",
            "DA Davidson": "DA 데이비슨",
            "Deutsche Bank": "도이치뱅크",
            "Evercore ISI Group": "에버코어 ISI 그룹",
            "Freedom Broker": "프리덤 브로커",
            "Freedom Capital Markets": "프리덤 캐피털 마켓",
            "Guggenheim": "구겐하임",
            "HC Wainwright & Co.": "HC 웨인라이트",
            "JP Morgan": "JP모건",
            "Jefferies": "제프리스",
            "Keefe": "키프",
            "Keybanc": "키뱅크",
            "Lake Street": "레이크 스트리트",
            "Leerink Partners": "리링크 파트너스",
            "LifeSci Capital": "라이프사이 캐피털",
            "Mizuho": "미즈호",
            "Morgan Stanley": "모건스탠리",
            "Needham": "니덤",
            "Oppenheimer": "오펜하이머",
            "Piper Sandler": "파이퍼 샌들러",
            "RBC Capital": "RBC 캐피털",
            "Raymond James": "레이먼드 제임스",
            "Rosenblatt": "로젠블랫",
            "Scotiabank": "스코샤뱅크",
            "Stephens & Co.": "스티븐스",
            "Stifel": "스티펄",
            "StoneX": "스톤엑스",
            "Susquehanna": "서스퀘하나",
            "TD Cowen": "TD 코웬",
            "Tigress Financial": "타이그리스 파이낸셜",
            "Truist Securities": "트루이스트 증권",
            "UBS": "유비에스",
            "Wedbush": "웨드부시",
            "Wells Fargo": "웰스파고",
            "Wolfe Research": "울프 리서치",
            "Citigroup": "씨티그룹",
            "Goldman Sachs": "골드만삭스",
            "JPMorgan": "JP모건",
            "Bank of America": "뱅크오브아메리카",
            "BofA Securities": "뱅크오브아메리카 증권",
            "Bernstein": "번스타인",
            "HSBC": "에이치에스비씨",
            "Cantor Fitzgerald": "캔터 피츠제럴드",
            "MoffettNathanson": "모펫네이선슨",
        }
        for english, korean in cases.items():
            with self.subTest(broker=english):
                row = job.build(item(
                    "%s, Reddit 투자의견 ‘매수’ 유지…목표주가 100달러→120달러 상향" % english,
                    "NYSE:RDDT"))
                firm_label = korean + ("사" if korean.endswith("증권") else " 증권사")
                self.assertEqual(row["title"],
                    "%s가 레딧의 목표주가를 100달러에서 120달러로 20%% 올렸다. 투자의견 매수는 유지했다." % firm_label)
                self.assertEqual(row["summary"], "")
                self.assertEqual(row["issues"], ["목표주가 20% 상향"])
                self.assertEqual(row["data_source"], "TradingView")
                self.assertEqual(row["source"], "개미지티피")
        row = job.build(item("Unknown Broker, Reddit 투자의견 ‘매수’ 유지", "NYSE:RDDT"))
        self.assertEqual(row["title"], "Unknown Broker 증권사가 레딧에 대한 투자의견 매수를 유지했다.")
        self.assertEqual(row["summary"], "")
        self.assertEqual(job.BROKER_KO.get("jefferies"), "제프리스")

    def test_keyword_headline_cases(self):
        cases = (
            ("‘매수’ 유지…목표주가 135달러→120달러 하향", "목표주가 하향"),
            ("‘매수’ 유지…목표주가 120달러→135달러 상향", "목표주가 상향"),
            ("‘매수’ 유지…목표주가 120달러 유지", "목표주가 유지"),
            ("‘매수’ 유지…목표주가 120달러 제시", "목표주가 제시"),
            ("‘매수’ 유지", "투자의견 유지"),
            ("‘보유’→‘매수’ 상향…목표주가 120달러→135달러 상향", "투자의견 상향"),
            ("‘매수’→‘보유’ 하향…목표주가 135달러→120달러 하향", "투자의견 하향"),
            ("‘보유’→‘매수’ 상향…목표주가 135달러→120달러 하향", "투자의견 상향"),
            ("‘매수’ 신규…목표주가 120달러 제시", "신규 투자의견"),
            ("‘매수’ 유지…목표주가 120달러", "투자의견 유지"),
            ("‘매수’ 상향", "투자의견 상향"),
            ("‘보유’ 하향", "투자의견 하향"),
        )
        for fragment, event in cases:
            with self.subTest(event=event, fragment=fragment):
                row = job.build(item("DA Davidson, Rubrik 투자의견 " + fragment, "NYSE:RBRK"))
                self.assertTrue(row["title"].startswith("DA 데이비슨 증권사가 루브릭"), row["title"])
                self.assertEqual(row["summary"], "")
                self.assertEqual(row["tickers"], ["RBRK"])
        row = job.build(item(
            "DA Davidson, Rubrik 투자의견 ‘매수’ 유지…목표주가 135달러→120달러 하향", "NYSE:RBRK"))
        self.assertEqual(row["title"], "DA 데이비슨 증권사가 루브릭의 목표주가를 135달러에서 120달러로 11.1% 내렸다. 투자의견 매수는 유지했다.")
        self.assertEqual(row["summary"], "")
        self.assertEqual(row["issues"], ["목표주가 11.1% 하향"])
        self.assertEqual(row["keyword"], "목표가 하향")
        self.assertEqual(row["data_source"], "TradingView")
        for direction, upside in (("상향", "12"), ("하향", "-3")):
            row = job.build(item(
                "Cisco 12개월 목표주가 95.5달러로 %s, 상승 여력 %s%%" % (direction, upside),
                "NASDAQ:CSCO"))
            self.assertTrue(row["title"].startswith("시스코 애널리스트 평균 목표주가가"))
            self.assertEqual(row["issues"], ["평균 목표주가 95.5달러 " + direction])
            self.assertEqual(row["data_source"], "FactSet")
            self.assertEqual(row["summary"], "")


if __name__ == "__main__":
    unittest.main()
