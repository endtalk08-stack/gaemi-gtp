"""Owner request: clear today's AI run mark (left by the early run) so the restart runs the fixed code now (current run is still the old code)."""
import json, os, subprocess, tempfile
from pathlib import Path
path = Path("/var/lib/gaemigtp-news/us-news-ai-state.json")
active = subprocess.run(["systemctl", "show", "gaemigtp-us-news-ai.service", "-p", "ActiveState"], capture_output=True, text=True).stdout.strip()
state = json.loads(path.read_text(encoding="utf-8"))
print("SERVICE", active, "LAST_DAY_BEFORE", state.get("last_day"))
if state.get("last_day") == "2026-12-03":
    state["last_day"] = "2026-11-27"
    mode = path.stat().st_mode & 0o777
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".us-news-ai-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.chmod(tmp, mode); os.replace(tmp, path)
print("LAST_DAY_AFTER", json.loads(path.read_text(encoding="utf-8")).get("last_day"), "PROFILES", len(state.get("profiles") or {}))
