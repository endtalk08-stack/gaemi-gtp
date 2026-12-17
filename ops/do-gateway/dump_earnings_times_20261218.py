"""Read-only: list every earnings row's time/tbd/result flag and today's request count. No writes."""
import json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
print("REQUESTS=%s DATE=%s" % (state.get("requests"), state.get("requests_date") or state.get("date")), flush=True)
print("KEYS=%s" % ",".join(sorted(k for k in state if not isinstance(state[k], (list, dict)))), flush=True)
for item in state.get("earnings") or []:
    print("E=%s|%s|%s|%s" % (item.get("ticker"), item.get("time"), item.get("time_tbd") is True,
                              item.get("eps_actual") is not None), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
