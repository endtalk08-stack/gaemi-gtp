"""Read-only: what the calendar job last published (economic + earnings)."""
import json, pathlib
s = json.loads(pathlib.Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text())
earn = s.get("earnings") or []
print("STATE fetched_at=%s requests_today=%s econ=%d earnings=%d" % (s.get("fetched_at"), s.get("requests"), len(s.get("items") or []), len(earn)), flush=True)
for e in earn[:25]:
    print("EARN %s | %s | %s | eps %s / %s" % (e["time"][:16], e["title"], e.get("session"), e.get("eps_actual"), e.get("eps_forecast")), flush=True)
# check 3
