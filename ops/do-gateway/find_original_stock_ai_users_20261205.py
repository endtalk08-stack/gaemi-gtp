"""Read-only: who runs staged_daily_groq_issues on the server, and the units' ExecStart lines."""
import os, re, subprocess, datetime
root = "/opt/gaemigtp-news/app"
for d, dirs, fs in os.walk(root):
    if "/venv" in d or "__pycache__" in d or "/." in d:
        continue
    for f in fs:
        if f.endswith(".py"):
            p = os.path.join(d, f)
            src = open(p, encoding="utf-8", errors="ignore").read()
            if "staged_daily_groq_issues" in src and not p.endswith("staged_daily_groq_issues.py"):
                print("USER", p, datetime.datetime.utcfromtimestamp(os.stat(p).st_mtime).isoformat()[:16])
                for i, line in enumerate(src.splitlines(), 1):
                    if "staged_daily_groq_issues" in line:
                        print("   ", i, line.strip()[:150])
for unit in sorted(os.listdir("/etc/systemd/system")):
    if unit.startswith("gaemigtp") and unit.endswith(".service"):
        txt = open("/etc/systemd/system/" + unit, encoding="utf-8", errors="ignore").read()
        ex = [l for l in txt.splitlines() if l.startswith("ExecStart")]
        state = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True).stdout.strip()
        enabled = subprocess.run(["systemctl", "is-enabled", unit], capture_output=True, text=True).stdout.strip()
        print("UNIT", unit, state, enabled, (ex[0][:140] if ex else ""))
