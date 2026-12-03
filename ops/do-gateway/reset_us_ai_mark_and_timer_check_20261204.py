"""Owner request: run the US AI analysis again today (clear today's mark; service must be idle).
Also prints the timer state so we know tomorrow's automatic run is scheduled."""
import json, os, subprocess, tempfile
from pathlib import Path
path = Path("/var/lib/gaemigtp-news/us-news-ai-state.json")
def show(unit, props):
    return subprocess.run(["systemctl", "show", unit, "-p", props], capture_output=True, text=True).stdout.strip().replace("\n", " ")
active = show("gaemigtp-us-news-ai.service", "ActiveState")
print("SERVICE", active)
print("TIMER", show("gaemigtp-us-news-ai.timer", "ActiveState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec"))
print("TIMER_FILE", subprocess.run(["systemctl", "cat", "gaemigtp-us-news-ai.timer"], capture_output=True, text=True).stdout.replace("\n", " | "))
state = json.loads(path.read_text(encoding="utf-8"))
print("LAST_DAY_BEFORE", state.get("last_day"))
if active == "ActiveState=inactive" and state.get("last_day") == "2026-12-03":
    state["last_day"] = "2026-11-27"
    mode = path.stat().st_mode & 0o777
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".us-news-ai-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.chmod(tmp, mode); os.replace(tmp, path)
print("LAST_DAY_AFTER", json.loads(path.read_text(encoding="utf-8")).get("last_day"))
