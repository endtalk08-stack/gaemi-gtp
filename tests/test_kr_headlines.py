import datetime as dt
import unittest
import html
from unittest.mock import patch

import backend.kr_headlines as job

XML = ("<rss><channel>"
       "<item><title>대구 도심 물들인 푸른 물결 - 연합뉴스</title><link>https://news.google.com/a</link>"
       "<pubDate>Sun, 29 Nov 2026 06:00:00 GMT</pubDate><source url=\"https://x\">연합뉴스</source></item>"
       "<item><title>A &amp; B - KBS 뉴스</title><link>https://news.google.com/b</link><source>KBS 뉴스</source></item>"
       "<item><title>링크 이상</title><link>javascript:x</link></item>"
       + "".join("<item><title>기사%d - 언론사</title><link>https://news.google.com/c%d</link><source>언론사</source></item>" % (i, i)
                 for i in range(40)) + "</channel></rss>")

def feed(*titles):
    return "<rss><channel>" + "".join(
        "<item><title>"+html.escape(title)+" - 시험신문</title>"
        "<link>https://news.google.com/"+str(i)+"</link>"
        "<pubDate>Mon, 30 Nov 2026 15:00:00 GMT</pubDate><source>시험신문</source></item>"
        for i, title in enumerate(titles)
    ) + "</channel></rss>"


class HeadlinesTest(unittest.TestCase):
    def test_parse_strips_source_and_keeps_30(self):
        items = job.parse(XML)
        self.assertEqual(len(items), 30)
        self.assertEqual((items[0]["title"], items[0]["source"]), ("대구 도심 물들인 푸른 물결", "연합뉴스"))
        self.assertEqual(items[0]["published_at"], "2026-11-29T06:00:00+00:00")
        self.assertEqual(items[1]["title"], "A & B")

    def test_failed_feed_keeps_last_list(self):
        uploads = []
        def broken(_url):
            raise OSError("down")
        self.assertEqual(job.run(fetcher=broken, upload=lambda p, k: uploads.append(p))["status"], "fetch_failed")
        self.assertEqual(uploads, [])
        out = job.run(dt.datetime(2026, 11, 29, tzinfo=dt.timezone.utc), fetcher=lambda _url: feed("코스피 반등", "뉴욕증시 상승"),
                      upload=lambda p, k: uploads.append((k, p)))
        self.assertEqual(out["status"], "published")
        self.assertEqual(uploads[0][0], "news/stocks/us/HEADLINES.json")

    def test_market_only_selection_and_personal_finance_exclusion(self):
        titles = ["코스피 6% 급등", "뉴욕증시 AI 관련주 반등", "테슬라 목표주가 상향",
                  "반도체 기업 공급계약 공시", "연준 FOMC 금리 전망",
                  "원·달러 환율 하락", "프로야구 KIA 감독 골프대회 우승",
                  "가수 새 앨범 발표", "교통사고 발생", "은행 예금금리 상승",
                  "기준금리 인상에 정기예금 연 4%", "이번 주가 가장 바쁜 주간",
                  "30억 달러 규모 행사", "드라마 주연 배우 발표"]
        actual = job.select_headlines([feed(*titles)])
        self.assertEqual([r["title"] for r in actual], titles[:6])

    def test_filters_before_cap_and_limits_macro(self):
        titles = ["일반 뉴스 "+str(i) for i in range(40)]
        titles += ["연준 기준금리 전망 "+str(i) for i in range(12)]
        titles += ["코스피 장중 흐름 "+str(i) for i in range(40)]
        items = job.select_headlines([feed(*titles)])
        self.assertEqual(len(items), 30)
        self.assertEqual(sum(job.classify_title(i["title"]) == "macro" for i in items), 6)
        self.assertEqual(sum(job.classify_title(i["title"]) == "stock" for i in items), 24)

    def test_duplicates_and_no_general_news_fallback(self):
        items = job.select_headlines([feed("코스피 급등", "일반 뉴스"),
                                      feed("코스피 급등", "야구 경기")])
        self.assertEqual(len(items), 1)
        uploads = []
        self.assertEqual(job.run(fetcher=lambda _url: feed("골프대회 우승"),
                                 upload=lambda p,k: uploads.append(p))["status"], "empty")
        self.assertEqual(uploads, [])

    def test_one_feed_failure_keeps_verified_market_items(self):
        calls = []
        def fetcher(url):
            calls.append(url)
            if url == job.MACRO_FEED:
                raise OSError("down")
            return feed("뉴욕증시 상승")
        uploads = []
        out = job.run(fetcher=fetcher, upload=lambda p,k: uploads.append((k,p)))
        self.assertEqual(set(calls), set(job.FEEDS))
        self.assertEqual(out, {"status":"published","items":1})
        self.assertEqual(uploads[0][0], job.OBJECT_KEY)
        self.assertEqual(uploads[0][1]["items"][0]["title"], "뉴욕증시 상승")

    def test_exact_search_feeds_verified_on_server(self):
        from urllib.parse import urlparse, parse_qs
        for url in job.FEEDS:
            parsed = urlparse(url)
            q = parse_qs(parsed.query)
            self.assertEqual(parsed.netloc, "news.google.com")
            self.assertEqual(parsed.path, "/rss/search")
            self.assertEqual(q["hl"], ["ko"])
            self.assertIn("when:1d", q["q"][0])


if __name__ == "__main__":
    unittest.main()
