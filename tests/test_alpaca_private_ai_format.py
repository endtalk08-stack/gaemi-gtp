import datetime as dt
import json
import hashlib
import unittest
from collections import Counter
from pathlib import Path
import importlib.util

SCRIPT = Path(__file__).resolve().parents[1] / "ops/do-gateway/test_alpaca_private_ai_format_20261208.py"
SPEC = importlib.util.spec_from_file_location("alpaca_private_ai_format_test_script", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class AlpacaPrivateAiFormatTest(unittest.TestCase):
    def test_uses_the_existing_alpaca_model_and_prompt(self):
        self.assertEqual(MODULE.alpaca.MODEL, "qwen/qwen3.8-27b")
        self.assertIn('"lines"', MODULE.alpaca.PROMPT)
        self.assertIn('"company_profiles"', MODULE.alpaca.PROMPT)
        self.assertIn("2~4어절", MODULE.alpaca.PROMPT)

    def test_production_accept_filter_runs_in_memory(self):
        now = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.timezone.utc).timestamp()
        names = {"AAPL": "애플"}
        good = {
            "id": 1001,
            "headline": "Apple explores a new AI app store",
            "symbols": ["AAPL"],
            "created_at": dt.datetime.fromtimestamp(now - 30, dt.timezone.utc).isoformat(),
            "summary": "Apple is exploring a new AI app store.",
            "content": "The company is reviewing a new storefront for AI applications.",
            "url": "https://example.com/apple-ai-store",
        }
        outside_top100 = dict(good, id=1002, symbols=["ZZZZ"])
        excluded = dict(good, id=1003, headline="Analyst upgrades Apple", url="https://example.com/analyst")
        no_content = dict(good, id=1004, summary="", content="", url="https://example.com/empty")
        articles = [good, outside_top100, excluded, no_content, dict(good)]

        rows, stats = MODULE.build_memory_queue(articles, names, now)
        self.assertEqual(len(rows), 1)
        self.assertEqual(stats["queued"], 1)
        self.assertEqual(stats["outside_top100"], 1)
        self.assertEqual(stats["existing_category"], 1)
        self.assertEqual(stats["no_content"], 1)
        self.assertEqual(stats["duplicate"], 1)


    def test_queue_batch_matches_the_production_three_article_limit(self):
        now = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.timezone.utc).timestamp()
        names = {"AAPL": "애플", "MSFT": "마이크로소프트", "NVDA": "엔비디아", "AMZN": "아마존"}
        articles = []
        for index, (symbol, company) in enumerate(names.items(), start=1):
            articles.append({
                "id": 2000 + index,
                "headline": company + " announces a verified product event",
                "symbols": [symbol],
                "created_at": dt.datetime.fromtimestamp(now - index * 10, dt.timezone.utc).isoformat(),
                "summary": "A factual summary for " + company,
                "content": "A factual article body for " + company,
                "url": "https://example.com/article-" + str(index),
            })
        rows, stats = MODULE.build_memory_queue(articles, names, now)
        self.assertEqual(stats["queued"], 4)
        self.assertEqual(len(rows), 3)

    def test_input_shape_matches_production_processor(self):
        now = 1_797_000_000.0
        raw = {
            "ticker": "AAPL",
            "tickers": ["AAPL", "MSFT"],
            "name": "애플",
            "headline": "애플 AI 앱스토어 검토",
            "summary": "기사 요약",
            "body": "기사 본문",
        }
        rows = [("id1", now, "AAPL", json.dumps(raw, ensure_ascii=False), "https://example.com/a")]
        inputs = MODULE.make_production_inputs(
            rows,
            {"AAPL": "애플", "MSFT": "마이크로소프트"},
            {"AAPL": "아이폰과 맥을 만드는 기업"},
        )
        item = inputs[0]
        self.assertEqual(item["id"], 1)
        self.assertEqual(item["company_profiles"], {"AAPL": "아이폰과 맥을 만드는 기업"})
        self.assertEqual(item["missing_profiles"], ["MSFT"])
        self.assertEqual(item["company_names"], {"AAPL": "애플", "MSFT": "마이크로소프트"})

    def test_payload_uses_production_request_settings(self):
        inputs = [{"id": 1, "ticker": "AAPL"}]
        payload = MODULE.build_payload(inputs)
        self.assertEqual(payload["model"], "qwen/qwen3.8-27b")
        self.assertEqual(payload["messages"][0]["content"], MODULE.alpaca.PROMPT)
        self.assertEqual(payload["messages"][1]["content"], json.dumps(inputs, ensure_ascii=False))
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["reasoning_effort"], "none")


    def test_public_preview_matches_alpaca_ai_body_export_shape(self):
        now = 1_797_000_000.0
        item = {
            "id": 1,
            "publish": True,
            "category": "제품",
            "title": "애플 AI 앱스토어 검토",
            "lines": ["애플이 AI 앱스토어 도입을 검토하고 있다.", "회사는 앱 개발자 생태계 확대 방안을 살피고 있다."],
            "keyword": "AI 앱스토어 검토",
            "company_profiles": {"MSFT": "마이크로소프트는 윈도우와 클라우드 서비스를 제공하는 기업이다."},
        }
        source_row = ("abc123", now, "AAPL", "{}", "https://example.com/a")
        source_input = {"ticker": "AAPL", "tickers": ["AAPL", "MSFT"], "missing_profiles": ["MSFT"]}
        preview = MODULE.make_public_feed_preview(
            item,
            source_row,
            source_input,
            {"AAPL": "애플은 아이폰과 맥을 만드는 기술 기업이다."},
        )
        self.assertEqual(preview["id"], hashlib.sha256(b"alpaca:abc123").hexdigest()[:16])
        self.assertEqual(preview["source"], "개미지티피")
        self.assertEqual(preview["article_format"], "ai_body")
        self.assertEqual(preview["summary"], item["lines"][0] + "\n\n" + item["lines"][1])
        self.assertEqual(preview["body"], preview["summary"])
        self.assertEqual(preview["company_profiles"], {
            "AAPL": "애플은 아이폰과 맥을 만드는 기술 기업이다.",
            "MSFT": item["company_profiles"]["MSFT"],
        })
        self.assertEqual(preview["keyword"], "AI 앱스토어 검토")
        self.assertEqual(preview["issues"], ["AI 앱스토어 검토"])
        self.assertEqual(preview["tickers"], ["AAPL", "MSFT"])

    def test_published_output_requires_two_lines_and_alpaca_categories(self):
        inputs = [{"id": 1}]
        valid = {
            "items": [{
                "id": 1, "publish": True, "title": "애플 AI 앱스토어 검토",
                "lines": ["애플이 AI 앱스토어 도입을 검토하고 있다.", "회사는 앱 개발자 생태계 확대 방안을 살피고 있다."],
                "category": "제품", "keyword": "AI 앱스토어 검토", "company_profiles": {}
            }]
        }
        self.assertEqual(len(MODULE.validate_result(valid, inputs)), 1)
        invalid = json.loads(json.dumps(valid, ensure_ascii=False))
        invalid["items"][0]["lines"] = ["한 문장뿐이다."]
        with self.assertRaisesRegex(RuntimeError, "invalid_two_sentence_body"):
            MODULE.validate_result(invalid, inputs)
        invalid = json.loads(json.dumps(valid, ensure_ascii=False))
        invalid["items"][0]["category"] = "지표"
        with self.assertRaisesRegex(RuntimeError, "invalid_category"):
            MODULE.validate_result(invalid, inputs)
        invalid = json.loads(json.dumps(valid, ensure_ascii=False))
        invalid["items"][0]["keyword"] = "제품"
        with self.assertRaisesRegex(RuntimeError, "invalid_keyword"):
            MODULE.validate_result(invalid, inputs)


if __name__ == "__main__":
    unittest.main()
