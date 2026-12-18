"""Read-only: first intraday runs of the option-flow news job (PR 868).

Prints the job's state for today (no key values), and one Alpaca snapshot page for the
current Top 1 symbol to show whether today's option volume arrives on the free feed.
GET only; at most a few Alpaca requests.
"""
import datetime as dt
import json
from pathlib import Path
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")

from backend import us_option_flow_news as job

now = dt.datetime.now(dt.timezone.utc)
state = job.read_state()
day = now.astimezone(job.NEW_YORK).date().isoformat()
rec = (state.get("days") or {}).get(day) or {}
print("now", now.isoformat(), "ny_day", day)
print("record", json.dumps({k: v for k, v in rec.items() if k != "oi"}, ensure_ascii=False))
oi = rec.get("oi") or {}
print("candidates_5000_plus", len(oi))
for osym, (val, date) in sorted(oi.items())[:15]:
    print("  oi", osym, val, date)
rows = [r for r in state.get("rows") or [] if (r.get("option") or {}).get("trade_date") == day]
print("rows_today", len(rows))
for r in rows[:10]:
    print("  ", r["published_at"], r["title"])
syms, problem = job.read_top20(job.TOP20_PATH, now)
print("top20", syms, problem)
if syms:
    client = job.Alpaca()
    from_day = job.next_trading_day(dt.date.fromisoformat(day)) + dt.timedelta(days=1)
    data = client.get(job.DATA + "/v1beta1/options/snapshots/" + syms[0] + "?feed=indicative&limit=1000&expiration_date_gte=" + from_day.isoformat())
    snaps = data.get("snapshots") or {}
    today = [(o, (s.get("dailyBar") or {})) for o, s in snaps.items() if str((s.get("dailyBar") or {}).get("t", "")).startswith(day)]
    vols = sorted((int(b.get("v") or 0) for _, b in today), reverse=True)
    print("probe", syms[0], "contracts_on_page", len(snaps), "with_today_bar", len(today), "top_volumes", vols[:5],
          "more_pages", bool(data.get("next_page_token")), "calls", client.calls)
