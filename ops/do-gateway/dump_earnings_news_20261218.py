"""Read-only: print earnings rows and 실적 news rows as JSON for an offline check. No writes."""
import json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
print("EARN=" + json.dumps(state.get("earnings") or [], ensure_ascii=False), flush=True)
print("NEWS=" + json.dumps([n for n in state.get("news") or [] if isinstance(n, dict) and n.get("category") == "실적"],
                           ensure_ascii=False), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
