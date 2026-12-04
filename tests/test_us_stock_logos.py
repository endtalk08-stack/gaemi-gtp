import unittest
from backend import us_stock_logos as logos


def quote(logoid):
    return lambda path: {"data": {"data": {"logoid": logoid}}}


class LogoTests(unittest.TestCase):
    def test_asks_only_new_tickers_and_remembers_missing(self):
        asked = []
        def get(path):
            asked.append(path)
            return {"data": {"data": {"logoid": {"quote/MU": "micron-technology"}.get(path, "")}}}
        items, n = logos.update(["NVDA", "MU", "ZZZ"], {"NVDA": "nvidia"}, get=get, sleeper=lambda s: None)
        self.assertEqual(asked, ["quote/MU", "quote/ZZZ"])
        self.assertEqual(items, {"NVDA": "nvidia", "MU": "micron-technology", "ZZZ": ""})
        self.assertEqual(n, 2)

    def test_bad_logo_id_is_dropped(self):
        self.assertEqual(logos.lookup("X", get=quote("<script>")), "")
        self.assertEqual(logos.lookup("X", get=quote("berkshire-hathaway")), "berkshire-hathaway")

    def test_upload_skips_empty(self):
        seen = {}
        def uploader(path, object_key):
            seen["key"] = object_key
            seen["body"] = path.read_text()
            return True
        payload = logos.upload({"NVDA": "nvidia", "ZZZ": ""}, uploader=uploader)
        self.assertEqual(payload["items"], {"NVDA": "nvidia"})
        self.assertEqual(seen["key"], "news/ai/us/LOGOS.json")


if __name__ == "__main__":
    unittest.main()
