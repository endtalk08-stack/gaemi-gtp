"""Read-only: economic calendar timer/service state and whether R2 has the calendar yet."""
import subprocess
for unit in ("gaemigtp-us-econ-calendar.timer", "gaemigtp-us-econ-calendar.service"):
    out = subprocess.run("systemctl show %s -p LoadState -p ActiveState -p SubState -p UnitFileState -p NextElapseUSecRealtime -p Result" % unit,
                         shell=True, capture_output=True, text=True).stdout.replace("\n", " | ")
    print("UNIT %s %s" % (unit, out), flush=True)
print("STATEFILE " + subprocess.run("ls -la /var/lib/gaemigtp-news/us-econ-calendar-state.json 2>&1", shell=True, capture_output=True, text=True).stdout.strip(), flush=True)
