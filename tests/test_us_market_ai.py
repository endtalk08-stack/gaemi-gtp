import datetime as dt
import unittest

from backend import us_market_ai as m

NOW = dt.datetime(2026, 12, 4, 6, 0, tzinfo=dt.timezone.utc)


def item(title, hours_ago, provider="Reuters"):
    return {"title": title, "provider": {"name": provider},
            "published": (NOW - dt.timedelta(hours=hours_ago)).timestamp()}


class MarketAiTests(unittest.TestCase):
    def test_headlines_keep_wire_market_wraps_only(self):
        items = [item("Wall Street ends mixed as chip stocks rally", 2),
                 item("Wall Street ends mixed as chip stocks rally", 3),
                 item("Jefferies downgrades Ashland, lowers price target", 1),
                 item("Stocks slide in Tokyo", 1, provider="Random Blog"),
                 item("Wall Street old story", 30),
                 item("Anthropic Rallies 12%: Stock Market Today", 4, provider="Benzinga")]
        rows, stats = m.collect_headlines("sp500", NOW, symbol_news=lambda s: items)
        self.assertEqual([r["title"] for r in rows],
                         ["Wall Street ends mixed as chip stocks rally", "Anthropic Rallies 12%: Stock Market Today"])

    def test_gold_needs_gold_in_the_title(self):
        items = [item("Gold slips as dollar firms", 1), item("Wall Street rallies", 1)]
        rows, _ = m.collect_headlines("gold", NOW, symbol_news=lambda s: items)
        self.assertEqual([r["title"] for r in rows], ["Gold slips as dollar firms"])

    def test_title_is_built_in_code(self):
        self.assertEqual(m.title("gold", {"change_pct": -1.53, "change": -50}, "달러 강세 부담"),
                         "달러 강세 부담으로 금 1.5% 하락")
        self.assertEqual(m.title("btc", {"change_pct": 2.1, "change": 1}, "양자 보안 우려로"),
                         "양자 보안 우려로 비트코인 2.1% 상승")
        self.assertEqual(m.title("us10y", {"change_pct": 0.4, "change": 0.021, "price": 5.07}, "추가 긴축 우려"),
                         "추가 긴축 우려로 미국 10년물 국채 금리 0.02%p 상승")

    def test_validate(self):
        good = {"keywords": ["반도체주 강세", "사이버보안주"],
                "lines": ["올랐어요.", "강세를 보였어요."], "source_ids": [1]}
        self.assertEqual(m.validate(good, 2), [])
        self.assertEqual(m.validate({**good, "keywords": []}, 2), [])   # no reason found: allowed
        self.assertIn("lines", m.validate({**good, "lines": ["a요.", "b요.", "c요."]}, 2))
        self.assertIn("source_ids", m.validate({**good, "source_ids": [5]}, 2))

    def test_no_reason_is_not_published_and_never_asked_again(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        calls = []
        def groq(msg):
            calls.append(msg)
            return {"keywords": [], "lines": [], "source_ids": []}, 100
        out = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[],
                        groq=groq, symbol_news=lambda s: [item("Gold falls", 1)], source="tv")
        self.assertEqual(out["status"], "no_reason")
        bad = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[],
                        groq=lambda msg: (calls.append(msg) or {"keywords": ["a"], "lines": ["x"], "source_ids": []}, 10),
                        symbol_news=lambda s: [item("Gold falls", 1)], source="tv")
        self.assertEqual(bad["status"], "invalid")
        self.assertEqual(len(calls), 2)   # one request each, no retry

    def test_message_names_the_us_subject_and_time(self):
        quotes = {"sox": {"price": 10000, "change_pct": 3.9, "change": 375}}
        msg = m.build_user_message("sox", quotes, [], [], [], [{"title": "Chips rally", "_published": NOW, "source": "x"}], now=NOW)
        self.assertIn("대상: 미국 반도체 업종 (SOX, 필라델피아 반도체지수)", msg)
        self.assertIn("기준: ", msg)
        self.assertEqual(set(m.DEFAULT_ASSETS), set(m.ASSETS))
        self.assertEqual(m.PACE_SECONDS, 180)

    def test_analyze_ok_and_no_news(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        answer = {"keywords": ["달러 강세 부담", "실질금리"],
                  "lines": ["a했어요.", "b했어요."], "source_ids": [1]}
        out = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[],
                        groq=lambda msg: (answer, 100), symbol_news=lambda s: [item("Gold falls", 1)], source="tv")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["title"], "달러 강세 부담으로 금 1.5% 하락")
        none = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[],
                         groq=None, symbol_news=lambda s: [], source="tv")
        self.assertEqual(none["status"], "no_news")

    def test_naver_keeps_titled_articles_since_previous_close(self):
        from email.utils import format_datetime
        def row(title, hours_ago, url):
            return {"title": title, "description": "요약", "link": url, "originallink": url,
                    "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}
        found = [row("국제 금값 하락…달러 강세", 1, "https://a/1"), row("순금 한 돈 시세", 1, "https://a/2"),
                 row("국제 금값 하락…달러 강세", 2, "https://b/1"), row("금값 오래된 기사", 40, "https://a/3"),
                 row("엔비디아 신제품", 1, "https://a/4")]
        rows, stats = m.collect_naver("gold", NOW, search=lambda q, **k: found, reader=lambda *a, **k: [])
        self.assertEqual([r["url"] for r in rows], ["https://a/1"])

    def test_tv_quote_uses_previous_close(self):
        data = {"data": {"data": {"lp": 5.072, "prev_close_price": 5.093, "ch": -0.021, "chp": -0.41}}}
        q = m.tv_quote("TVC:US10Y", get=lambda path: data)
        self.assertEqual((q["change"], q["change_pct"]), (-0.021, -0.41))

    def test_naver_newest_first_and_excludes_domestic_gold(self):
        from email.utils import format_datetime
        def row(title, hours_ago, url):
            return {"title": title, "description": "", "link": url, "originallink": url,
                    "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}
        found = [row("금 선물 %d" % i, 1 + i, "https://n/%d" % i) for i in range(6)]
        found += [row("오늘 금시세 금값 상승", 0.5, "https://x/1"),
                  row("국제유가·금값 마감…달러 강세에 하락", 8, "https://w/1")]
        rows, _ = m.collect_naver("gold", NOW, search=lambda q, **k: found, reader=lambda *a, **k: [])
        urls = [r["url"] for r in rows]
        self.assertEqual(urls, ["https://n/%d" % i for i in range(6)])   # newest 6, no wrap priority
        self.assertNotIn("https://x/1", urls)

    def test_naver_only_no_wire_titles(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        out = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[], groq=None,
                        symbol_news=lambda s: [item("Gold falls", 1)], search=lambda q, **k: [],
                        reader=lambda *a, **k: [])
        self.assertEqual(out["status"], "no_news")

    def test_dxy_skips_won_dollar_articles(self):
        from email.utils import format_datetime
        def row(title, url):
            return {"title": title, "description": "", "link": url, "originallink": url,
                    "pubDate": format_datetime(NOW - dt.timedelta(hours=1))}
        found = [row("원·달러 환율 1316원 마감", "https://a/1"), row("[뉴욕환시] 달러화 강세…고용지표 호조", "https://a/2")]
        rows, _ = m.collect_naver("dxy", NOW, search=lambda q, **k: found, reader=lambda *a, **k: [])
        self.assertEqual([r["url"] for r in rows], ["https://a/2"])


if __name__ == "__main__":
    unittest.main()
