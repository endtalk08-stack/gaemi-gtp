import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend import tv_news_collect as job

NOW = dt.datetime(2026, 11, 30, 0, 0, tzinfo=dt.timezone.utc)
TS = int((NOW - dt.timedelta(hours=1)).timestamp())


def fake(category, lang):
    if category == "stock":
        return [{"id": "r1", "title": "엔비디아 상승" if lang == "ko" else "Nvidia rises", "published": TS,
                 "provider": {"name": "Reuters"}, "relatedSymbols": [{"symbol": "NASDAQ:NVDA"}]}]
    if category == "economic":
        return [{"id": "r1", "title": "Nvidia rises", "published": TS, "provider": {"name": "Reuters"}},
                {"id": "old", "title": "old", "published": TS - 10 * 86400, "provider": {"name": "X"}}]
    return []


class CollectTest(unittest.TestCase):
    def test_everything_kept_merged_by_id_and_throttled(self):
        path = Path(tempfile.mkdtemp()) / "raw.json"
        out = job.run(NOW, fetcher=fake, state_path=path, publisher=lambda *a: None)
        self.assertEqual(out["new"], 2)
        rows = job.read_state(path)["items"]
        self.assertEqual(len(rows), 1)                       # 7-day window drops "old"
        r = rows[0]
        self.assertEqual((r["title_ko"], r["title_en"], r["categories"], r["symbols"]),
                         ("엔비디아 상승", "Nvidia rises", ["stock", "economic"], ["NASDAQ:NVDA"]))
        self.assertEqual(job.read_state(path)["requests"], 16)
        self.assertEqual(job.run(NOW + dt.timedelta(minutes=10), fetcher=fake, state_path=path, publisher=lambda *a: None)["status"], "not_due")
        self.assertEqual(job.run(NOW + dt.timedelta(minutes=61), fetcher=fake, state_path=path, publisher=lambda *a: None)["status"], "collected")


if __name__ == "__main__":
    unittest.main()
