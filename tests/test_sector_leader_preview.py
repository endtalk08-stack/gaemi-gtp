import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import sector_leader_preview as app


class SectorLeaderPreviewTest(unittest.TestCase):
    def data(self, market):
        keys, provider, zone, _ = app.CONFIG[market]
        now = dt.datetime(2026, 12, 28, 17, 0, tzinfo=zone)
        entries = list(keys.items())
        def row(i, code, name, change):
            return {"rank": i, "code": code, "name": name,
                    "change_pct": change, "stocks": [
                        {"symbol": f"STOCK{j}", "name": f"기업{j}", "change_pct": 4-j}
                        for j in range(1, 4)]}
        strong = [row(i+1, *entries[i], 3-i) for i in range(3)]
        weak = [row(len(keys)-i, *entries[-i-1], -3+i) for i in range(3)]
        snapshot = {"ok": True, "market": market, "source": provider, "mode": "close",
                    "session_date": now.date().isoformat(), "stale": False,
                    "fetched_at": now.isoformat(), "as_of": now.isoformat(),
                    "sector_count": len(keys), "valid_count": len(keys),
                    "items": strong, "weak_items": weak}
        evidence = [
            {"id": "source-1", "related_ticker": strong[0]["code"], "url": "https://example.com/verified",
             "title": "해당 업종 ETF 관련 보도", "at": now.isoformat()},
            {"id": "unrelated", "related_ticker": "UNRELATED", "url": "https://example.com/unrelated",
             "title": "다른 업종 보도", "at": now.isoformat()},
        ]
        return snapshot, evidence, now

    def test_actual_entrypoint_both_markets(self):
        for market in ("kr", "us"):
            snapshot, evidence, now = self.data(market)
            actual = app.preview(snapshot, evidence, market, now)
            self.assertEqual(actual["status"], "preview")
            self.assertEqual(actual["source_ids"], ["source-1"])
            self.assertNotEqual(actual["title"], actual["headline_keyword"])
            self.assertIn("+3.00%", actual["title"])
            self.assertGreaterEqual(len(actual["lines"]), 4)
            self.assertNotIn("다른 업종 보도", " ".join(actual["lines"]))
            with tempfile.TemporaryDirectory() as temp:
                a,b=Path(temp)/"snapshot.json",Path(temp)/"sources.json"
                a.write_text(json.dumps(snapshot), encoding="utf-8")
                b.write_text(json.dumps(evidence), encoding="utf-8")
                with patch.object(app, "preview", side_effect=lambda s,e,m: app_preview(s,e,m,now)):
                    out=io.StringIO()
                    with contextlib.redirect_stdout(out):
                        code=app.main(["--market",market,"--snapshot",str(a),"--sources",str(b)])
                self.assertEqual(code,0)
                self.assertEqual(json.loads(out.getvalue()),actual)

    def test_fails_closed(self):
        for market in ("kr","us"):
            snapshot,evidence,now=self.data(market)
            for change in ({"mode":"live"},{"stale":True},{"partial":True},{"valid_count":1},
                           {"session_date":"2026-12-27"}):
                self.assertEqual(app.preview({**snapshot,**change},evidence,market,now)["status"],"skip")
            self.assertEqual(app.preview(snapshot,evidence[1:],market,now)["status"],"skip")
            self.assertEqual(app.preview(snapshot,[{**evidence[0],"at":(now+dt.timedelta(minutes=1)).isoformat()}],market,now)["status"],"skip")
            snapshot["items"][0]["change_pct"]=snapshot["items"][1]["change_pct"]
            self.assertEqual(app.preview(snapshot,evidence,market,now)["status"],"skip")


app_preview = app.preview

if __name__ == "__main__":
    unittest.main()
