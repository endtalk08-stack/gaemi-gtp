"""Publish the owner-approved completed closing batch through the existing news feed, no model call."""
import datetime as dt, json, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
from backend.us_news_shared import read_r2_json
m.storage_environment()
report = read_r2_json("private/broadcast-popular/kr-popular-pilot-2026-12-22.json")
assert report.get("completed") is True and report.get("mode") == "private_admin_popular_pilot" and report.get("slot") == "close"
assert report.get("rank_as_of") == "2026-12-22T15:30:00+09:00"
assert dt.datetime.now(m.KST).date().isoformat() == "2026-12-22"
projected = {}
batch = {**report,"updated_at":dt.datetime.now(m.KST).isoformat()}
previous = read_r2_json(m.PUBLIC_SUMMARY_KEY)
assert isinstance(previous,dict) and previous.get("publication_enabled") is True
def capture(data,key):
    assert key == m.PUBLIC_SUMMARY_KEY
    projected.update(data)
count = m.publish_intraday(batch, lambda key: previous, capture)
rows = [row for row in projected["items"] if "-2026-12-22-close-" in row["id"]]
assert count == len(rows) == 8
for row in rows:
    source = next(x for x in report["rows"] if x["name"] == row["stock_name"])
    words = source["reply"]["lines"]
    assert " ".join(row["lines"]) == (" ".join(words) if isinstance(words,list) else words)
    assert row["keyword"] == source["reply"]["headline_keyword"]
    assert row["url"] == source["selected_sources"][0]["url"]
assert {r["id"] for r in previous["items"]}.issubset({r["id"] for r in projected["items"]})
# Confirm no other writer changed existing feed since the read.
assert read_r2_json(m.PUBLIC_SUMMARY_KEY) == previous
m.private_upload(projected,m.PUBLIC_SUMMARY_KEY)
print("CLOSE_NEWS_PUBLISHED="+json.dumps({"count":count,"all_rows":len(projected["items"]),"source_report_unchanged":True},ensure_ascii=False),flush=True)
