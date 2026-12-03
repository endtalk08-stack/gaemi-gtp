"""Read-only: AI news service state, recent journal, and installed timer schedule."""
import subprocess
run = lambda *a: subprocess.run(list(a), capture_output=True, text=True).stdout
print("SERVICE", run("systemctl", "show", "gaemigtp-us-news-ai.service", "-p", "ActiveState", "-p", "SubState", "-p", "ExecMainStartTimestamp").replace("\n", " | "))
print(run("journalctl", "-u", "gaemigtp-us-news-ai.service", "--since", "-20min", "--no-pager"))
print("TIMERCAL", run("systemctl", "show", "gaemigtp-us-news-ai.timer", "-p", "TimersCalendar", "-p", "FragmentPath", "-p", "LastTriggerUSec"))
