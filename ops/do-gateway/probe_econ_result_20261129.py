"""Read-only: timer state and what the economic calendar job published."""
import json, subprocess, pathlib
print("TIMER " + subprocess.run("systemctl show gaemigtp-us-econ-calendar.timer -p ActiveState -p UnitFileState -p NextElapseUSecRealtime -p LastTriggerUSec",
      shell=True, capture_output=True, text=True).stdout.replace("\n", " | "), flush=True)
p = pathlib.Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
if p.exists():
    s = json.loads(p.read_text())
    items = s.get("items") or []
    print("STATE fetched_at=%s requests_today=%s items=%d names_cached=%d" % (s.get("fetched_at"), s.get("requests"), len(items), len(s.get("names") or {})), flush=True)
    for i in items[:12]:
        print("ITEM %s | %s | %s / %s / %s" % (i["time"][:16], i["title"], i["actual"], i["forecast"], i["previous"]), flush=True)
else:
    print("STATE none yet", flush=True)
