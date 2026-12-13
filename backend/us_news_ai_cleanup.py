"""One-off (owner 2026-12-05): after the 12:13 KST run of all 50, remove every earlier
analysis from the site list (news/ai/us/TOP20.json). Only items generated at or after
CUTOFF stay. Nothing is analysed; no AI call."""
import datetime as dt
import sys

from backend import us_news_ai_daily as job

CUTOFF = dt.datetime(2026, 12, 5, 3, 10, tzinfo=dt.timezone.utc)


def keep(item):
    try:
        when = dt.datetime.fromisoformat(str(item.get("generated_at")).replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return False
    return when >= CUTOFF


def main():
    data = job.read_r2_json("news/ai/us/TOP20.json")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("list_unavailable")
    kept = [i for i in items if isinstance(i, dict) and keep(i)]
    job.upload_json(dict(data, items=kept), "news/ai/us/TOP20.json")
    print("[cleanup] removed=%d left=%d" % (len(items) - len(kept), len(kept)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
