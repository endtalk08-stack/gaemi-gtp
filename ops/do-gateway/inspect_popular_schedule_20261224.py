"""Read-only: inspect only popularity scheduling units; no start/restart or AI calls."""
import subprocess,re,pathlib
def show(*cmd):
    out=subprocess.run(cmd,text=True,capture_output=True)
    print(out.stdout.strip() or "(no matching units)",flush=True)
show("systemctl","list-timers","--all","--no-pager","gaemigtp-*popular*")
show("systemctl","list-unit-files","--no-pager","gaemigtp-*popular*")
for unit in ("gaemigtp-kr-popular-full10-test.service","gaemigtp-us-popular-close.service"):
    show("systemctl","show",unit,"--property=UnitFileState,ActiveState,TriggeredBy,FragmentPath")
for p in sorted(pathlib.Path("/etc/systemd/system").glob("gaemigtp-*popular*.timer")):
    print("TIMER",p.name)
    for line in p.read_text().splitlines():
        if line.strip().startswith(("OnCalendar=","Unit=","Persistent=","AccuracySec=")):print(line)
for p in [pathlib.Path("/etc/crontab"),*pathlib.Path("/etc/cron.d").glob("*")]:
    try:
        for line in p.read_text().splitlines():
            if not line.strip().startswith("#") and "gaemigtp-kr-popular-full10-test.service" in line:print("SCHEDULE",p.name,line)
    except (OSError,UnicodeError):pass
