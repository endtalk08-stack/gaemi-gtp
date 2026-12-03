"""Read-only: AI news service/timer state, run mark, and recent journal lines."""
import json, subprocess
run = lambda *a: subprocess.run(list(a), capture_output=True, text=True).stdout
print("SERVICE", run("systemctl", "show", "gaemigtp-us-news-ai.service", "-p", "ActiveState", "-p", "Result", "-p", "ExecMainStartTimestamp", "-p", "ExecMainExitTimestamp").replace("\n", " | "))
print("TIMER", run("systemctl", "show", "gaemigtp-us-news-ai.timer", "-p", "ActiveState", "-p", "LastTriggerUSec", "-p", "TimersCalendar").replace("\n", " | "))
s = json.load(open("/var/lib/gaemigtp-news/us-news-ai-state.json"))
print("LAST_DAY", s.get("last_day"), "PROFILES", len(s.get("profiles") or {}))
print(run("journalctl", "-u", "gaemigtp-us-news-ai.service", "--since", "-14h", "--no-pager")[-3000:])
