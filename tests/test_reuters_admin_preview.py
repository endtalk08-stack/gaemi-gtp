import unittest
from unittest.mock import patch
from backend import reuters_admin_preview as p

class ReutersPreviewTest(unittest.TestCase):
    def setUp(self):
        p.STATE.update(items=[],symbols=[],fetched_at=None,summary={})
        self.symbols=["NASDAQ:T"+str(i) for i in range(30)]
        self.rank={"data":{"data":[{"symbol":s,"type":"stock"} for s in self.symbols]}}
        self.row={"id":"test-reuters","title":"Test","published":1798153200,"provider":{"id":"reuters"},
                  "relatedSymbols":[{"symbol":self.symbols[0]},{"symbol":self.symbols[1]}],
                  "storyPath":"/news/test/","permission":"headline"}
    def test_one_list_and_one_summary_with_cache(self):
        with patch.object(p,"tv",side_effect=[self.rank,{"data":{"items":[self.row,self.row,dict(self.row,id="other",provider={"id":"other"})]}},{"data":{"id":"test-reuters","astDescription":{"children":[{"text":"Source text supported by the provider."}]}}}]) as tv, patch.object(p,"request_json",return_value={"choices":[{"message":{"content":"원문 요약입니다."},"finish_reason":"stop"}],"usage":{"total_tokens":50}}) as ai:
            out=p.fetch_list()
            self.assertEqual(len(out["symbols"]),30)
            self.assertEqual(len(out["items"]),1)
            self.assertEqual(tv.call_count,2)
            self.assertEqual(tv.call_args.args[1]["symbol"],",".join(self.symbols))
            self.assertEqual(tv.call_args.args[1]["provider"],"reuters")
            ai.assert_not_called()
            p.fetch_list()
            self.assertEqual(tv.call_count,2)
            with self.assertRaisesRegex(RuntimeError,"article_not_in_list"):p.summarize("not-selected")
            answer=p.summarize("test-reuters")
            self.assertEqual(answer["summary"],"원문 요약입니다.")
            self.assertEqual(ai.call_count,1)
            self.assertEqual(ai.call_args.args[2]["model"],p.MODEL)
            self.assertNotIn("문장",ai.call_args.args[2]["messages"][0]["content"])
            p.summarize("test-reuters")
            self.assertEqual(ai.call_count,1)
            self.assertEqual(tv.call_count,3)
    def test_missing_body_does_not_call_model(self):
        p.STATE["items"]=[self.row]
        with patch.object(p,"tv",return_value={"data":{"id":"test-reuters"}}),patch.object(p,"request_json") as ai:
            with self.assertRaisesRegex(RuntimeError,"body_unavailable"):p.summarize("test-reuters")
            ai.assert_not_called()
