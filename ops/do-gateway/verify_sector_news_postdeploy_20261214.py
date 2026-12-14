"""Read-only check after PR #753 deploy: is the 1-minute calendar job healthy? No writes."""
import subprocess
u = "gaemigtp-us-econ-calendar.service"
r = subprocess.run(["systemctl", "show", u, "--property=Result,ExecMainStatus,ExecMainExitTimestamp"], capture_output=True, text=True)
print("UNIT=" + r.stdout.replace("\n", " "), flush=True)
j = subprocess.run(["journalctl", "-u", u, "--since", "-6min", "--no-pager", "-o", "short-iso"], capture_output=True, text=True)
lines = j.stdout.splitlines()
fails = [l for l in lines if "failed" in l.lower() or "Traceback" in l or "Error" in l]
print("RUNS=%d" % sum(1 for l in lines if "Finished" in l or "Deactivated successfully" in l), flush=True)
print("SECTOR_LINES=%d" % sum(1 for l in lines if "[us-sector-news]" in l), flush=True)
for l in fails[-10:]:
    print("FAIL=" + l[:240], flush=True)
for l in lines[-12:]:
    print("JOURNAL=" + l[:240], flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
