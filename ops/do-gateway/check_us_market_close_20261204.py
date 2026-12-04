import subprocess
for u in ("gaemigtp-us-market-close.service", "gaemigtp-us-market-close.timer"):
    r = subprocess.run(["systemctl", "show", "-p", "ActiveState,UnitFileState,LastTriggerUSec,NextElapseUSecRealtime,ExecMainStartTimestamp", u], capture_output=True, text=True)
    print(u, r.stdout.replace("\n", " | "))
r = subprocess.run(["journalctl", "-u", "gaemigtp-us-market-close.service", "-n", "8", "--no-pager"], capture_output=True, text=True)
print(r.stdout[-1500:])
