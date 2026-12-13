import datetime as dt
import io
import json
import unittest
import urllib.error
from backend import us_macro_news as job

class RetentionTests(unittest.TestCase):
    def test_public_prune_is_conditional_and_preserves_recent_and_metadata(self):
        now = dt.datetime(2026, 12, 14, tzinfo=dt.timezone.utc)
        calls = []
        class Reply(io.BytesIO):
            headers = {"ETag": '"original"'}
        def request(method, key, body=None, etag=None):
            field = job.RETENTION_KEYS[key]
            if method == "GET":
                return Reply(json.dumps({"ok": True, "metadata": "unchanged", "items": [
                    {"id": "old", field: (now-dt.timedelta(hours=24, seconds=1)).isoformat()},
                    {"id": "new", field: (now-dt.timedelta(hours=23)).isoformat()},
                ]}).encode())
            self.assertEqual(etag, '"original"')
            data = json.loads(body)
            self.assertEqual(data["metadata"], "unchanged")
            self.assertEqual([r["id"] for r in data["items"]], ["new"])
            calls.append(key)
            if len(calls) == 1:
                raise urllib.error.HTTPError(key, 412, "changed", {}, None)
            return Reply()
        job.prune_public_news(now, request=request)
        self.assertEqual(set(calls), set(job.RETENTION_KEYS))

    def test_exact_24h_boundary(self):
        now = dt.datetime(2026, 12, 14, tzinfo=dt.timezone.utc)
        self.assertTrue(job.within_news_retention({"published_at": (now-dt.timedelta(hours=24)).isoformat()}, now))
        self.assertFalse(job.within_news_retention({"published_at": (now-dt.timedelta(hours=24, seconds=1)).isoformat()}, now))
