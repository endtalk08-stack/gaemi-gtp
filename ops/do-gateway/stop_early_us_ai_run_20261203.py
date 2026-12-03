"""Stop the AI run that the timer restart started early (07:26 ET) and clear today's run mark,
so the scheduled 10:30 ET run happens. Saved company intros are kept."""
import json, subprocess, os, tempfile, datetime as dt
from pathlib import Path
print("STOP", subprocess.run(["systemctl", "stop", "gaemigtp-us-news-ai.service"], capture_output=True, text=True).returncode)
print("SERVICE", subprocess.run(["systemctl", "show", "gaemigtp-us-news-ai.service", "-p", "ActiveState"], capture_output=True, text=True).stdout.strip())
path = Path("/var/lib/gaemigtp-news/us-news-ai-state.json")
state = json.loads(path.read_text(encoding="utf-8"))
print("LAST_DAY_BEFORE", state.get("last_day"), "PROFILES", len(state.get("profiles") or {}))
if state.get("last_day") == "2026-12-03":
    state["last_day"] = "2026-11-27"
    st = path.stat()
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".us-news-ai-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.chown(tmp, st.st_uid, st.st_gid); os.chmod(tmp, st.st_mode & 0o777)
    os.replace(tmp, path)
print("LAST_DAY_AFTER", json.loads(path.read_text(encoding="utf-8")).get("last_day"))
print(subprocess.run(["journalctl", "-u", "gaemigtp-us-news-ai.service", "--since", "-10min", "--no-pager"], capture_output=True, text=True).stdout[-1500:])
print("TIMERCAL", subprocess.run(["systemctl", "show", "gaemigtp-us-news-ai.timer", "-p", "TimersCalendar"], capture_output=True, text=True).stdout.strip())
