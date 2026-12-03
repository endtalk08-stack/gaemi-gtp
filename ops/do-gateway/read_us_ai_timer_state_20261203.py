"""Read-only: AI news timer/service state and last runs."""
import subprocess
for unit in ("gaemigtp-us-news-ai.timer", "gaemigtp-us-news-ai.service"):
    out = subprocess.run(["systemctl", "show", unit, "-p", "UnitFileState", "-p", "ActiveState", "-p", "NextElapseUSecRealtime",
                          "-p", "LastTriggerUSec", "-p", "Result", "-p", "ExecMainExitTimestamp"], capture_output=True, text=True).stdout
    print("UNIT", unit, out.replace("\n", " | "))
print(subprocess.run(["journalctl", "-u", "gaemigtp-us-news-ai.service", "-n", "12", "--no-pager"], capture_output=True, text=True).stdout)
