"""Korean RSS parser and migration test; no network or production changes."""
import datetime as dt
import email.utils
import unittest
from backend import us_beincrypto_ko as bic

NOW=dt.datetime(2027,1,2,12,tzinfo=dt.timezone.utc)
DATE=NOW-dt.timedelta(hours=13)
URL="https://kr.beincrypto.com/example-article/"
TITLE="이란 관련 국제시장 뉴스"
BODY1="원문에 해당하는 가상의 테스트 기사 문단입니다. "*8
BODY2="기사의 다른 핵심 사실을 담고 있는 두 번째 본문 문단입니다. "*6

def rss():
    date=email.utils.format_datetime(DATE)
    return f"""<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
    <item><title>{TITLE}</title><link>{URL}?utm_source=x</link><pubDate>{date}</pubDate><description>짧은 설명</description>
    <content:encoded><![CDATA[<style>.some{{color:#000}}</style><script>bad script</script>
    <div class="advertisement"><p>광고 문단</p></div><p>{BODY1}</p><div class="related-post"><p>관련 기사 링크</p></div>
    <p>{BODY2}</p><aside><p>옆면 광고 문단</p></aside><p>{BODY2}</p>]]></content:encoded></item>
    <item><title>본문 없는 기사</title><link>https://kr.beincrypto.com/missing/</link><pubDate>{date}</pubDate>
    <description>{BODY1}</description></item>
    <item><title>외부 사이트</title><link>https://example.com/</link><pubDate>{date}</pubDate></item>
    </channel></rss>""".encode()

class RSSMigrationTest(unittest.TestCase):
    def test_parse_article_content_only(self):
        rows=bic.select(bic.parse_rss(rss()),NOW)
        self.assertEqual(len(rows),2)
        row=next(x for x in rows if x["title"]==TITLE)
        self.assertEqual(row["url"],URL)
        detail=bic.prepare(row)
        self.assertIsNotNone(detail)
        self.assertIn(BODY1.strip(),detail["body"])
        self.assertIn(BODY2.strip(),detail["body"])
        self.assertEqual(detail["body"].count(BODY2.strip()),1)
        self.assertNotIn("bad script",detail["body"])
        self.assertNotIn("광고 문단",detail["body"])
        self.assertNotIn("관련 기사 링크",detail["body"])
        self.assertIsNone(bic.prepare(next(x for x in rows if x["title"]=="본문 없는 기사")))
        self.assertEqual(bic.select(bic.parse_rss(rss()),NOW+dt.timedelta(hours=12)),[])
    def test_migrate_published_without_duplicate_or_analysis_change(self):
        old_id="old_tv_article_id"
        old_article={"id":old_id,"title":TITLE,"published_at":DATE.isoformat(),"url":"https://kr.tradingview.com/news/old"}
        old_item={"id":old_id,"title":"AI가 작성한 다른 제목","source_published_at":DATE.isoformat(),"published_at":NOW.isoformat(),
                  "ai_analyzed_at":NOW.isoformat(),"source_url":old_article["url"],"url":old_article["url"],"summary":"기존 요약"}
        state={"items":[old_item],"source_pending":{old_id:{"article":old_article,"status":"published"}},"attempts":{old_id:{"count":2}},"dirty":False}
        rows=[x for x in bic.select(bic.parse_rss(rss()),NOW) if x["title"]==TITLE]
        bic.merge_source_candidates(state,rows)
        self.assertEqual(list(state["source_pending"]),[old_id])
        self.assertEqual(len(state["items"]),1)
        preserved=state["items"][0]
        self.assertEqual(preserved["id"],old_id)
        self.assertEqual(preserved["url"],URL)
        self.assertEqual(preserved["summary"],"기존 요약")
        self.assertEqual(preserved["ai_analyzed_at"],NOW.isoformat())
        self.assertEqual(state["attempts"][old_id]["count"],2)
        self.assertNotIn("verified",state["source_pending"][old_id])
        self.assertTrue(state["dirty"])
        bic.merge_source_candidates(state,rows)
        self.assertEqual(len(state["source_pending"]),1)
    def test_pending_retains_legacy_attempts_and_uses_rss_body(self):
        row=next(x for x in bic.select(bic.parse_rss(rss()),NOW) if x["title"]==TITLE)
        old={"id":"legacy","title":TITLE,"published_at":DATE.isoformat(),"url":"https://kr.tradingview.com/news/old"}
        state={"items":[],"source_pending":{"legacy":{"article":old,"status":"ai_invalid"}},"attempts":{"legacy":{"count":1}},"dirty":False}
        bic.merge_source_candidates(state,[row])
        p=state["source_pending"]
        self.assertEqual(list(p),["legacy"])
        self.assertEqual(p["legacy"]["verified"]["id"],"legacy")
        self.assertEqual(p["legacy"]["verified"]["url"],URL)
        self.assertEqual(p["legacy"]["status"],"ai_invalid")
        self.assertEqual(state["attempts"]["legacy"]["count"],1)
        self.assertNotIn("rss_body",p["legacy"]["article"])
    def test_canonical_url_matching_different_source_title(self):
        row=next(x for x in bic.select(bic.parse_rss(rss()),NOW) if x["title"]==TITLE)
        state={"items":[],"source_pending":{"legacy":{"article":{"id":"legacy","title":"과거 제목","published_at":DATE.isoformat(),"url":URL+"?utm_source=x"},"status":"received"}},"attempts":{}}
        bic.merge_source_candidates(state,[row])
        self.assertEqual(list(state["source_pending"]),["legacy"])
        self.assertEqual(state["source_pending"]["legacy"]["verified"]["title"],TITLE)

if __name__=="__main__":unittest.main()
