"""Read-only: confirm deployed us_macro_news.py has the Lee line and the timer still runs."""
import hashlib, subprocess
p = "/opt/gaemigtp-news/app/backend/us_macro_news.py"
b = open(p, "rb").read()
print("FILE_HAS_LEE_LINE", "이재명 대통령으로 표기".encode() in b)
print("FILE_GIT_SHA", hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest())
for prop in ("ActiveState", "Result", "ExecMainExitTimestamp"):
    print("SERVICE", prop, subprocess.run(["systemctl", "show", "gaemigtp-us-macro-news.service", "--property=" + prop, "--value"], capture_output=True, text=True).stdout.strip())
print("TIMER_NEXT", subprocess.run(["systemctl", "show", "gaemigtp-us-macro-news.timer", "--property=NextElapseUSecRealtime", "--value"], capture_output=True, text=True).stdout.strip())
print(subprocess.run(["journalctl", "-u", "gaemigtp-us-macro-news.service", "--since", "-8min", "--no-pager", "-o", "short-iso"], capture_output=True, text=True).stdout[-1500:])
