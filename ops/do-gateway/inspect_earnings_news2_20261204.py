"""Read-only: own news in the calendar state by category; earnings items with actuals."""
import json, collections
from pathlib import Path
d = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text())
news = d.get("news") or []
print("NEWS", len(news), dict(collections.Counter(n.get("category") for n in news)))
for n in [n for n in news if n.get("category") in ("실적", "투자의견")][-12:]:
    print("ROW", n.get("category"), n.get("published_at"), n.get("tickers"), n.get("issues"), str(n.get("title"))[:70])
earn = d.get("earnings") or []
done = [e for e in earn if e.get("eps_actual") is not None or e.get("revenue") is not None]
print("EARN", len(earn), "with_actual", len(done))
for e in done[-12:]:
    print("E", e.get("ticker"), e.get("time"), e.get("eps_actual"), e.get("revenue") is not None)
print("UPCOMING", [(e.get("ticker"), e.get("time")) for e in earn if e.get("eps_actual") is None][:20])
