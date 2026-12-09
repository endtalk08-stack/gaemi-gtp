import io
import json
import unittest
from backend import us_fed_own_news as fed


BODY = ("The Committee announced its policy decision. Economic activity continued to expand. "
        "Inflation remained elevated and the Committee emphasized its price stability goal.")
HTML = '<html><body><nav><p>Unrelated navigation that must not be included in the article.</p></nav><div id="article"><h3>FOMC statement</h3><p>' + BODY + '</p><p>For media inquiries, please contact the press office.</p></div></body></html>'


class FedNewsTests(unittest.TestCase):
    def test_extract_only_article_body(self):
        title, body = fed.parse_article(HTML)
        self.assertEqual(title, "FOMC statement")
        self.assertEqual(body, BODY)

    def test_no_article_no_ai(self):
        with self.assertRaises(ValueError):
            fed.parse_article("<p>" + BODY + "</p>")

    def test_no_keyword_whitelist(self):
        summary = {"lines": ["연준이 정책 결정 내용을 발표했다.", "물가는 높은 수준을 유지했다."],
                   "keyword": "통화정책 성명"}
        self.assertEqual(fed.normalize(summary), summary)
        summary["keyword"] = ""
        self.assertEqual(len(fed.normalize(summary)["lines"]), 2)

    def test_two_sentences_inside_one_array_item_are_preserved(self):
        result = fed.normalize({
            "lines": ["연준은 기준금리 목표 범위를 0.25%p 인상했다. 물가상승률은 2% 목표보다 높은 수준이라고 밝혔다."],
            "keyword": "기준금리 0.25%p 인상"
        })
        self.assertEqual(len(result["lines"]), 2)
        self.assertEqual(result["keyword"], "기준금리 0.25%p 인상")
        self.assertIn("0.25%p", result["lines"][0])

    def test_non_fed_source_rejected(self):
        with self.assertRaises(ValueError):
            fed.official_url("https://example.com/newsevents/statement.htm")

    def test_independent_request_shape(self):
        def opener(req, timeout):
            data = json.loads(req.data)
            self.assertEqual(data["model"], "openai/gpt-oss-20b")
            self.assertEqual(data["messages"][0]["content"], fed.SYSTEM_PROMPT)
            self.assertIn(BODY, data["messages"][1]["content"])
            self.assertNotIn("오늘 움직임:", data["messages"][1]["content"])
            self.assertEqual(data["response_format"]["json_schema"]["name"], "fed_factual_news")
            return io.BytesIO(json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                    "lines": ["연준이 정책 결정을 발표했다.", "물가는 높은 수준을 유지했다."],
                    "keyword": "통화정책 성명"
                })}}], "model": fed.MODEL, "usage": {"total_tokens": 100}
            }).encode())
        result = fed.summarize({"url": fed.TEST_URL, "title": "FOMC statement", "body": BODY},
                               api_key="unit-test-only", opener=opener)
        self.assertEqual(result["keyword"], "통화정책 성명")
        self.assertEqual(result["source_url"], fed.TEST_URL)


if __name__ == "__main__":
    unittest.main()
