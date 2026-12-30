import datetime as dt
import email.utils
import tempfile
import unittest
from pathlib import Path
from backend import us_bitcoin_own_news as btc

NOW=dt.datetime(2026,12,30,12,tzinfo=dt.timezone.utc)
LINES=["첫 문장.", "둘째 문장.", "셋째 문장.", "넷째 문장."]

class BitcoinOwnNewsTest(unittest.TestCase):
    def test_variable_length_summary(self):
        article={"id":"abc", "url":"https://www.theblock.co/post/bitcoin", "published_at":NOW.isoformat()}
        self.assertIn("문장 수를 정하지 말고",btc.PROMPT)
        for count in (1,3,4):
            item=btc.build_item(article,{"lines":LINES[:count],"keyword":"비트코인 시장 동향"},NOW)
            self.assertEqual(item["summary"],"\n\n".join(LINES[:count]))
            self.assertEqual(item["article_format"],"bitcoin_two_sentence_summary")
            self.assertEqual(item["markets"],["비트코인"])
            self.assertEqual(item["source_url"],article["url"])
        for invalid in ([],[""],["첫 문장.",None],["가"*901]):
            self.assertIsNone(btc.build_item(article,{"lines":invalid,"keyword":"비트코인 시장 동향"},NOW))

    def test_run_publishes_full_summary_once_without_live_requests(self):
        raw=(f"<rss><channel><item><title>Bitcoin headline</title><link>https://www.theblock.co/post/bitcoin</link>"
             f"<description>Bitcoin news.</description><pubDate>{email.utils.format_datetime(NOW)}</pubDate>"
             "</item></channel></rss>").encode()
        calls,published=[],[]
        def analyzer(pending):
            calls.extend(pending)
            return [{"id":1,"lines":LINES,"keyword":"비트코인 시장 동향"}],{"total_tokens":100}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"state.json"
            kwargs={"state_path":path,"fetcher":lambda:raw,"analyzer":analyzer,"uploader":published.append}
            self.assertEqual(btc.run(NOW,**kwargs)["status"],"published")
            self.assertEqual(published[0]["items"][0]["summary"],"\n\n".join(LINES))
            self.assertEqual(btc.run(NOW+btc.EVERY,**kwargs)["status"],"no_new")
        self.assertEqual(len(calls),1)
        self.assertEqual(len(published),1)
