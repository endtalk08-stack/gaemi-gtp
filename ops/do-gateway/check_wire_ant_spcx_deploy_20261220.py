"""Read-only: confirm deployed news_rules.py has ANT/SPCX first and the macro news job still runs."""
import glob, hashlib, os, subprocess, sys
app = "/opt/gaemigtp-news/app"
p = app + "/backend/news_rules.py"
b = open(p, "rb").read()
sha = lambda data: hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
print("FILE_GIT_SHA", sha(b))
befores = sorted(glob.glob("/var/backups/gaemi-gateway/news_rules.py.*.before"))
if befores:
    try:
        print("BEFORE_GIT_SHA", sha(open(befores[-1], "rb").read()), "(main had a33f447c213a555d90591c2583f9e50b237fc6a3)")
    except OSError as e:
        print("BEFORE_UNREADABLE", type(e).__name__)
else:
    print("BEFORE_NONE")
sys.path.insert(0, app)
from backend import news_rules
print("TICKERS", news_rules.tickers_in("Anthropic's Claude iOS app: some users unable to sign in with Apple"))
print("TICKERS", news_rules.tickers_in("SpaceX launches Starlink satellites"))
for prop in ("ActiveState", "Result", "ExecMainExitTimestamp"):
    print("SERVICE", prop, subprocess.run(["systemctl", "show", "gaemigtp-us-macro-news.service", "--property=" + prop, "--value"], capture_output=True, text=True).stdout.strip())
print("TIMER_NEXT", subprocess.run(["systemctl", "show", "gaemigtp-us-macro-news.timer", "--property=NextElapseUSecRealtime", "--value"], capture_output=True, text=True).stdout.strip())
print(subprocess.run(["journalctl", "-u", "gaemigtp-us-macro-news.service", "--since", "-8min", "--no-pager", "-o", "short-iso"], capture_output=True, text=True).stdout[-1200:])
