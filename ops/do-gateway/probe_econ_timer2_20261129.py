"""Read-only: calendar timer schedule and last service result."""
import subprocess
sh = lambda c: subprocess.run(c, shell=True, capture_output=True, text=True).stdout.replace("\n", " | ")
print("TIMER " + sh("systemctl show gaemigtp-us-econ-calendar.timer -p ActiveState -p NextElapseUSecMonotonic -p NextElapseUSecRealtime -p LastTriggerUSec"), flush=True)
print("SVC " + sh("systemctl show gaemigtp-us-econ-calendar.service -p ActiveState -p Result -p ExecMainExitTimestamp -p ExecMainStatus"), flush=True)
print("LIST " + sh("systemctl list-timers gaemigtp-us-econ-calendar.timer --no-pager"), flush=True)
