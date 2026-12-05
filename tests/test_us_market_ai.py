import datetime as dt
import unittest

from backend import us_market_ai as m

NOW = dt.datetime(2026, 12, 4, 6, 0, tzinfo=dt.timezone.utc)


def naver(title, hours_ago, url):
    from email.utils import format_datetime
    return {"title": title, "description": "요약", "link": url, "originallink": url,
            "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}


def stored(rows):
    return [{"title": r["title"], "url": r["originallink"], "description": r["description"],
             "published_at": r["pubDate"]} for r in rows]


class MarketAiTests(unittest.TestCase):
    def test_validate(self):
        good = {"keywords": ["반도체주 강세", "사이버보안주"],
                "lines": ["올랐어요.", "강세를 보였어요."], "source_ids": [1]}
        self.assertEqual(m.validate(good, 2), [])
        self.assertEqual(m.validate({**good, "keywords": []}, 2), [])   # no reason found: allowed
        self.assertIn("lines", m.validate({**good, "lines": ["a요.", "b요.", "c요."]}, 2))
        self.assertIn("source_ids", m.validate({**good, "source_ids": [5]}, 2))

    def test_no_reason_is_not_published_and_never_asked_again(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        news = lambda: [naver("국제 금값 하락", 1, "https://a/1")]
        calls = []
        def groq(msg):
            calls.append(msg)
            return {"keywords": [], "lines": [], "source_ids": []}, 100
        out = m.analyze("gold", now=NOW, quotes=quotes, groq=groq, fetch=lambda a: stored(news()), reader=lambda *a, **k: [])
        self.assertEqual(out["status"], "no_reason")
        bad = m.analyze("gold", now=NOW, quotes=quotes,
                        groq=lambda msg: (calls.append(msg) or {"keywords": ["a"], "lines": ["x"], "source_ids": []}, 10),
                        fetch=lambda a: stored(news()), reader=lambda *a, **k: [])
        self.assertEqual(bad["status"], "invalid")
        self.assertEqual(len(calls), 2)   # one request each, no retry

    def test_message_is_like_the_stock_message(self):
        quotes = {"sox": {"price": 10000, "change_pct": 3.9, "change": 375}}
        msg = m.build_user_message("sox", quotes, [{"title": "반도체 강세", "_published": NOW, "source": "네이버", "body": "본문"}])
        self.assertEqual(msg, "대상: 필라델피아 반도체 (SOX)\n오늘 움직임: 상승\n\n기사:\n[1] (네이버, 12-04 15:00) 반도체 강세 / 본문")
        self.assertEqual(set(m.DEFAULT_ASSETS), set(m.ASSETS))

    def test_analyze_ok_keeps_keywords_and_no_news(self):
        quotes = {"gold": {"price": 3600, "change_pct": -1.5, "change": -50}}
        answer = {"keywords": ["달러 강세 부담", "실질금리"], "lines": ["a했어요.", "b했어요."], "source_ids": [1]}
        out = m.analyze("gold", now=NOW, quotes=quotes, groq=lambda msg: (answer, 100),
                        fetch=lambda a: stored([naver("국제 금값 하락", 1, "https://a/1")]), reader=lambda *a, **k: [])
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["keywords"], ["달러 강세 부담", "실질금리"])
        self.assertNotIn("title", out)
        none = m.analyze("gold", now=NOW, quotes=quotes, groq=None, fetch=lambda a: stored([]),
                         reader=lambda *a, **k: [])
        self.assertEqual(none["status"], "no_news")

    def test_bodies_are_read_without_link_text(self):
        seen = {}
        def reader(items, **kw):
            seen.update(kw)
            return [{"text": "가" * 400}]
        rows, _ = m.collect_naver("gold", NOW, fetch=lambda a: stored([naver("국제 금값 하락", 1, "https://a/1")]), reader=reader)
        self.assertTrue(seen.get("skip_links"))
        self.assertEqual(rows[0]["body"], "가" * 400)

    def test_naver_keeps_titled_articles_since_previous_close(self):
        from email.utils import format_datetime
        def row(title, hours_ago, url):
            return {"title": title, "description": "요약", "link": url, "originallink": url,
                    "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}
        found = [row("국제 금값 하락…달러 강세", 1, "https://a/1"), row("순금 한 돈 시세", 1, "https://a/2"),
                 row("국제 금값 하락…달러 강세", 2, "https://b/1"), row("금값 오래된 기사", 40, "https://a/3"),
                 row("엔비디아 신제품", 1, "https://a/4")]
        rows, stats = m.collect_naver("gold", NOW, fetch=lambda a: stored(found), reader=lambda *a, **k: [])
        self.assertEqual([r["url"] for r in rows], ["https://a/1", "https://b/1"])   # one per link, like the stock AI

    def test_tv_quote_uses_previous_close(self):
        data = {"data": {"data": {"lp": 5.072, "prev_close_price": 5.093, "ch": -0.021, "chp": -0.41}}}
        q = m.tv_quote("TVC:US10Y", get=lambda path: data)
        self.assertEqual((q["change"], q["change_pct"]), (-0.021, -0.41))

    def test_naver_newest_first(self):
        from email.utils import format_datetime
        def row(title, hours_ago, url):
            return {"title": title, "description": "", "link": url, "originallink": url,
                    "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}
        found = [row("금 선물 %d" % i, 1 + i, "https://n/%d" % i) for i in range(6)]
        found += [row("오늘 금시세 금값 상승", 0.5, "https://x/1"),
                  row("국제유가·금값 마감…달러 강세에 하락", 8, "https://w/1")]
        rows, _ = m.collect_naver("gold", NOW, fetch=lambda a: stored(found), reader=lambda *a, **k: [])
        urls = [r["url"] for r in rows]
        self.assertEqual(urls, ["https://x/1"] + ["https://n/%d" % i for i in range(5)])   # newest 6, no extra filter

    def test_dxy_skips_won_dollar_articles(self):
        from email.utils import format_datetime
        def row(title, url):
            return {"title": title, "description": "", "link": url, "originallink": url,
                    "pubDate": format_datetime(NOW - dt.timedelta(hours=1))}
        found = [row("원·달러 환율 1316원 마감", "https://a/1"), row("[뉴욕환시] 달러화 강세…고용지표 호조", "https://a/2")]
        rows, _ = m.collect_naver("dxy", NOW, fetch=lambda a: stored(found), reader=lambda *a, **k: [])
        self.assertEqual([r["url"] for r in rows], ["https://a/2"])

    def test_publish_uploads_ok_items_with_sources(self):
        answer = {"keywords": ["달러 강세"], "lines": ["금이 내렸어요.", "부담이 됐어요."], "source_ids": [1]}
        uploaded = {}
        orig = (m.fetch_quotes, m.analyze)
        m.fetch_quotes = lambda ids: {"gold": {"price": 1, "change_pct": -1.5, "change": -50}}
        real = orig[1]
        m.analyze = lambda a, **k: real(a, groq=lambda msg: (answer, 10),
                                        fetch=lambda a: stored([naver("국제 금값 하락", 1, "https://a/1")]),
                                        reader=lambda *x, **kw: [], **k)
        try:
            import tempfile, os
            with tempfile.TemporaryDirectory() as d:
                m.run(["gold"], now=NOW, output=os.path.join(d, "o.json"), publish=True,
                      upload=lambda payload, key: uploaded.update({key: payload}))
        finally:
            m.fetch_quotes, m.analyze = orig
        item = uploaded["news/ai/us/MARKET.json"]["items"][0]
        self.assertEqual((item["asset"], item["keywords"], item["change_pct"]), ("gold", ["달러 강세"], -1.5))
        self.assertEqual(item["sources"][0]["url"], "https://a/1")

    def test_collect_keeps_24_hours_in_r2(self):
        uploaded = {}
        old = {"title": "국제 금값 상승", "url": "https://old/1", "published_at": (NOW - dt.timedelta(hours=30)).isoformat(),
               "collected_at": (NOW - dt.timedelta(hours=30)).isoformat()}
        kept = m.collect_asset("gold", now=NOW, search=lambda q, **k: [naver("국제 금값 하락", 1, "https://a/1")],
                               read_stored=lambda a: [old], upload=lambda payload, key: uploaded.update({key: payload}))
        self.assertEqual(kept, 1)
        self.assertEqual([i["url"] for i in uploaded["news/markets/us/gold.json"]["items"]], ["https://a/1"])


if __name__ == "__main__":
    unittest.main()
