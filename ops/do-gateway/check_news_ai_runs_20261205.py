import subprocess
r = subprocess.run(["journalctl", "-u", "gaemigtp-us-news-ai.service", "--since", "-4days", "--no-pager", "-o", "short-iso"], capture_output=True, text=True)
lines = r.stdout.splitlines()
for l in lines:
    if "done day" in l or "Starting" in l or "naver" in l.lower() and ("error" in l.lower() or "fail" in l.lower() or "429" in l):
        print(l[-220:])
print("TOTAL_LINES", len(lines))
