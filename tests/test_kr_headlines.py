import datetime as dt
import unittest

import backend.kr_headlines as job

XML = ("<rss><channel>"
       "<item><title>대구 도심 물들인 푸른 물결 - 연합뉴스</title><link>https://news.google.com/a</link>"
       "<pubDate>Sun, 29 Nov 2026 06:00:00 GMT</pubDate><source url=\"https://x\">연합뉴스</source></item>"
       "<item><title>A &amp; B - KBS 뉴스</title><link>https://news.google.com/b</link><source>KBS 뉴스</source></item>"
       "<item><title>링크 이상</title><link>javascript:x</link></item>"
       + "".join("<item><title>기사%d - 언론사</title><link>https://news.google.com/c%d</link><source>언론사</source></item>" % (i, i)
                 for i in range(40)) + "</channel></rss>")


class HeadlinesTest(unittest.TestCase):
    def test_parse_strips_source_and_keeps_30(self):
        items = job.parse(XML)
        self.assertEqual(len(items), 30)
        self.assertEqual((items[0]["title"], items[0]["source"]), ("대구 도심 물들인 푸른 물결", "연합뉴스"))
        self.assertEqual(items[0]["published_at"], "2026-11-29T06:00:00+00:00")
        self.assertEqual(items[1]["title"], "A & B")

    def test_failed_feed_keeps_last_list(self):
        uploads = []
        def broken():
            raise OSError("down")
        self.assertEqual(job.run(fetcher=broken, upload=lambda p, k: uploads.append(p))["status"], "fetch_failed")
        self.assertEqual(uploads, [])
        out = job.run(dt.datetime(2026, 11, 29, tzinfo=dt.timezone.utc), fetcher=lambda: XML,
                      upload=lambda p, k: uploads.append((k, p)))
        self.assertEqual(out["status"], "published")
        self.assertEqual(uploads[0][0], "news/stocks/us/HEADLINES.json")


if __name__ == "__main__":
    unittest.main()
